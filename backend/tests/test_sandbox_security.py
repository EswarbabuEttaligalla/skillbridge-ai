"""Sandbox escape attempts must fail; legitimate solutions must pass."""

from app.services.sandbox import evaluate_python, evaluate_sql

TESTS = [{"call": "solve([1, 2, 3, 4])", "expected": 6}]


def test_legitimate_code_and_safe_imports_pass():
    result = evaluate_python(
        "from collections import Counter\n"
        "def solve(nums):\n"
        "    print('noise' * 500)\n"
        "    return sum(n for n in nums if n % 2 == 0)",
        TESTS,
    )
    assert result["passed"] == 1


def test_dangerous_imports_blocked():
    for module in ("os", "sys", "subprocess", "socket", "shutil", "pathlib", "io"):
        result = evaluate_python(f"import {module}\ndef solve(nums):\n    return 6", TESTS)
        assert result["passed"] == 0, module
        assert "not allowed" in (result["error"] or "")


def test_open_eval_exec_unavailable():
    for code in (
        "def solve(nums):\n    return open('/etc/passwd').read()",
        "def solve(nums):\n    return eval('6')",
        "def solve(nums):\n    exec('x = 6')\n    return x",
    ):
        assert evaluate_python(code, TESTS)["passed"] == 0


def test_subclass_escape_blocked_by_audit_hook():
    code = (
        "def solve(nums):\n"
        "    for cls in ().__class__.__base__.__subclasses__():\n"
        "        if cls.__name__ == '_wrap_close':\n"
        "            return cls.__init__.__globals__['system']('id')\n"
        "    return 0"
    )
    result = evaluate_python(code, TESTS)
    assert result["passed"] == 0
    assert "not allowed" in str(result)


def test_sql_injection_and_attach_blocked():
    fixture = {"setup": ["CREATE TABLE t (id INTEGER)", "INSERT INTO t VALUES (1)"], "expected_rows": [[1]]}
    assert evaluate_sql("SELECT id FROM t", fixture)["passed"] is True
    assert evaluate_sql("SELECT id FROM t; DROP TABLE t", fixture)["passed"] is False
    assert evaluate_sql("ATTACH DATABASE '/tmp/x.db' AS x", fixture)["passed"] is False
    assert evaluate_sql("SELECT load_extension('x')", fixture)["passed"] is False
