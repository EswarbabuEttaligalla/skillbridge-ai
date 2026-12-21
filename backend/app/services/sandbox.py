"""Sandboxed code/SQL evaluation in a separate, isolated process.

Student code never runs inside the API server. Defence in depth:

1. **Namespace isolation (when available):** the runner executes under
   ``unshare --user --map-root-user --net --mount`` with tmpfs mounted over
   ``/home`` and ``/root``, so student code has no network and cannot read
   application files, resume storage or credentials. Availability is probed
   once; hosts that forbid user namespaces (some container runtimes) fall
   back to the in-process controls below — for production scale, run this
   module in a dedicated sandbox container/VM pool regardless.
2. **Audit hook:** blocks file writes, reads outside ``/tmp`` and system
   library paths, sockets, subprocesses, ``os.system``/exec/fork/spawn and
   ctypes — including via ``__subclasses__`` style escapes, because audit
   events fire regardless of how the call was reached.
3. **Restricted builtins + import allow-list:** no ``open``/``eval``/``exec``;
   only safe standard-library modules may be imported by student code.
4. **Resource limits:** CPU, memory, file size, open files and wall-clock
   timeout; student stdout is discarded so prints cannot corrupt results
   or exhaust memory.
"""

import json
import logging
import resource
import shutil
import subprocess
import sys
import tempfile

from app.core.config import get_settings

SANDBOX_DISABLED_MESSAGE = (
    "Code execution is unavailable in this deployment "
    "(SANDBOX_MODE=disabled). Coding and SQL questions are excluded "
    "until secure container isolation is available."
)


def sandbox_enabled() -> bool:
    """False only when explicitly disabled for public free-tier hosting."""
    return get_settings().sandbox_mode.strip().lower() != "disabled"


logger = logging.getLogger("skillbridge.sandbox")

_RUNNER = r"""
import builtins, io, json, sys

ALLOWED_IMPORTS = {
    "bisect", "collections", "dataclasses", "functools", "heapq", "itertools",
    "math", "operator", "random", "re", "statistics", "string", "typing",
}
_real_import = builtins.__import__

def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    top = name.split(".")[0]
    if top not in ALLOWED_IMPORTS:
        raise ImportError(f"Import of '{name}' is not allowed in assessments")
    return _real_import(name, globals, locals, fromlist, level)

def _audit(event, args):
    if event == "open":
        path = str(args[0]) if args else ""
        mode = str(args[1]) if len(args) > 1 and args[1] else "r"
        writable = any(flag in mode for flag in "wax+")
        allowed = path.startswith(("/tmp/", "/usr/", "/etc/localtime", "/proc/self/"))
        if writable or not allowed:
            raise PermissionError("File access is not allowed in assessments")
    elif event.startswith(("socket.", "subprocess.", "ctypes.")) or event in {
        "os.system", "os.exec", "os.fork", "os.posix_spawn", "os.kill",
        "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.chown",
        "os.link", "os.symlink", "os.truncate", "pty.spawn",
    }:
        raise PermissionError(f"Operation '{event}' is not allowed in assessments")

sys.addaudithook(_audit)

payload = json.load(sys.stdin)
code, tests = payload["code"], payload["tests"]
safe_builtins = {
    name: getattr(builtins, name)
    for name in dir(builtins)
    if name not in {
        "open", "eval", "exec", "compile", "input", "globals", "locals",
        "vars", "help", "breakpoint", "exit", "quit", "__import__",
    }
}
safe_builtins["__import__"] = _guarded_import
safe_builtins["print"] = lambda *a, **k: None
namespace = {"__builtins__": safe_builtins, "__name__": "__student__"}
results = []
real_stdout = sys.stdout
try:
    sys.stdout = io.StringIO()
    try:
        exec(compile(code, "<student>", "exec"), namespace)
    finally:
        sys.stdout = real_stdout
except BaseException as exc:
    print(json.dumps({"error": f"{type(exc).__name__}: {exc}", "results": []}))
    sys.exit(0)
for test in tests:
    try:
        sys.stdout = io.StringIO()
        try:
            value = eval(test["call"], namespace)
        finally:
            sys.stdout = real_stdout
        json.dumps(value)  # ensure serialisable before reporting
        results.append({"call": test["call"], "expected": test["expected"],
                        "actual": value, "passed": value == test["expected"]})
    except BaseException as exc:
        sys.stdout = real_stdout
        results.append({"call": test["call"], "expected": test["expected"],
                        "actual": None, "passed": False,
                        "error": f"{type(exc).__name__}: {exc}"})
print(json.dumps({"error": None, "results": results}))
"""

_SQL_RUNNER = r"""
import json, sqlite3, sys

def _audit(event, args):
    if event == "open":
        path = str(args[0]) if args else ""
        if not path.startswith(("/tmp/", "/usr/")):
            raise PermissionError("File access is not allowed")
    elif event.startswith(("socket.", "subprocess.", "ctypes.")):
        raise PermissionError("Operation not allowed")

sys.addaudithook(_audit)
payload = json.load(sys.stdin)
conn = sqlite3.connect(":memory:")

def _authorizer(action, p1, p2, db_name, trigger):
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA):
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and (p2 or "").lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK

conn.set_authorizer(_authorizer)
try:
    for statement in payload["setup"]:
        conn.execute(statement)
    cursor = conn.execute(payload["query"])
    rows = [list(row) for row in cursor.fetchmany(100)]
    print(json.dumps({"error": None, "rows": rows}))
except Exception as exc:
    print(json.dumps({"error": f"{type(exc).__name__}: {exc}", "rows": []}))
"""

_namespace_available: bool | None = None


def _probe_namespace() -> bool:
    """Check once whether user+net+mount namespaces are usable here."""
    global _namespace_available
    if _namespace_available is None:
        unshare = shutil.which("unshare")
        if not unshare or not shutil.which("python3"):
            _namespace_available = False
        else:
            try:
                proc = subprocess.run(
                    [
                        unshare,
                        "--user",
                        "--map-root-user",
                        "--net",
                        "--mount",
                        "sh",
                        "-c",
                        "mount -t tmpfs tmpfs /home && /usr/bin/python3 -c 'pass'",
                    ],
                    capture_output=True,
                    timeout=10,
                )
                _namespace_available = proc.returncode == 0
            except (subprocess.TimeoutExpired, OSError):
                _namespace_available = False
        logger.info("sandbox namespace isolation available: %s", _namespace_available)
    return _namespace_available


def _limits() -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_STACK, (32 * 1024 * 1024, 32 * 1024 * 1024))


def _command(script: str, tmp: str) -> list[str]:
    if _probe_namespace():
        # System python only (stdlib runner); tmpfs hides /home and /root,
        # net namespace removes all networking.
        wrapper = (
            "mount -t tmpfs tmpfs /home 2>/dev/null; "
            "mount -t tmpfs tmpfs /root 2>/dev/null; "
            'exec /usr/bin/python3 -I -c "$1"'
        )
        return [
            "unshare",
            "--user",
            "--map-root-user",
            "--net",
            "--mount",
            "sh",
            "-c",
            wrapper,
            "sandbox",
            script,
        ]
    return [sys.executable, "-I", "-c", script]


def _run(script: str, payload: dict, timeout: float = 5.0) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            proc = subprocess.run(
                _command(script, tmp),
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=tmp,
                preexec_fn=_limits,
                env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "HOME": tmp, "TMPDIR": tmp},
            )
        except subprocess.TimeoutExpired:
            return {"error": "Execution timed out", "results": [], "rows": []}
    stdout = (proc.stdout or "")[-20000:]
    if proc.returncode != 0 or not stdout.strip():
        return {
            "error": (proc.stderr or "Sandbox execution failed").strip()[-500:],
            "results": [],
            "rows": [],
        }
    try:
        return json.loads(stdout.strip().splitlines()[-1])
    except ValueError:
        return {"error": "Sandbox returned invalid output", "results": [], "rows": []}


def evaluate_python(code: str, tests: list[dict]) -> dict:
    if len(code) > 20000:
        return {"error": "Code too long", "results": [], "passed": 0, "total": len(tests)}
    outcome = _run(_RUNNER, {"code": code, "tests": tests})
    results = outcome.get("results", [])
    return {
        "error": outcome.get("error"),
        "results": results,
        "passed": sum(1 for r in results if r.get("passed")),
        "total": len(tests),
    }


def evaluate_sql(query: str, fixture: dict) -> dict:
    lowered = query.strip().lower()
    if len(query) > 5000 or not lowered.startswith("select") or ";" in lowered.rstrip(";"):
        return {"error": "Only a single SELECT query is allowed", "rows": [], "passed": False}
    if any(word in lowered for word in ("attach", "pragma", "load_extension")):
        return {"error": "That SQL operation is not allowed", "rows": [], "passed": False}
    outcome = _run(_SQL_RUNNER, {"setup": fixture["setup"], "query": query})
    rows = outcome.get("rows", [])
    expected = fixture["expected_rows"]

    def normalise(value):
        return [round(v, 2) if isinstance(v, float) else v for v in value]

    passed = [normalise(r) for r in rows] == [normalise(r) for r in expected]
    return {"error": outcome.get("error"), "rows": rows, "expected_rows": expected, "passed": passed}
