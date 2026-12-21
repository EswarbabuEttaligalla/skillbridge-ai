# SkillBridge AI — Security Architecture & Known Risks

Internal review only — no independent security assessment or certification has been done.

## Implemented controls
- **Auth:** Argon2id (OWASP params, rehash-on-login), password policy, timing-equalised
  login, generic forgot-password, single-use hashed verification/reset tokens,
  15-minute JWT access tokens, rotating hashed refresh tokens in httpOnly cookies with
  reuse detection + family revocation, session list/revoke, auth rate limiting.
- **Authorisation:** server-side RBAC for student / placement officer / college admin /
  platform admin; public registration creates students only; tenant isolation enforced
  in service/query layer; unauthorised student/resume/conversation lookups return 404.
- **Files:** PDF/DOCX allow-list with magic-byte checks, size limit, private storage with
  opaque keys and 0600 permissions, ownership-checked downloads, path-traversal guard.
- **Code execution:** student code/SQL runs in a separate child process — never in the
  API process — with user/net/mount namespace isolation when available (no network,
  tmpfs over /home and /root), an audit hook blocking file/socket/subprocess access
  including subclass escapes, restricted builtins, an import allow-list, and
  CPU/memory/file/open-file rlimits with a wall-clock timeout. Escape attempts are
  covered by `backend/tests/test_sandbox_security.py`. On public free-tier
  hosting set `SANDBOX_MODE=disabled`: coding/SQL assessment questions and
  coding interview questions are excluded, and any such submission returns a
  clear unavailable message without executing untrusted code
  (`backend/tests/test_sandbox_disabled.py`).
- **AI safety:** resume/JD/retrieved text treated as untrusted data, not instructions;
  model output validated, never sets scores; RAG retrieval owner-scoped; citations required.
- **Platform:** security headers, HSTS in production, CORS allow-list, request IDs,
  secret-free structured logging, global error handlers, production config fail-fast,
  API docs disabled in production, audit logging of sensitive operations.
- **Privacy:** data export, password-confirmed account deletion with cascades,
  data minimisation in analytics (aggregates; student rows only for authorised staff).

## Known risks / remaining work
1. Email provider not connected (console only) — verification/reset delivery unverified.
2. Rate limiting is in-memory per process; move to Redis before multi-instance deploy.
3. Refresh cookie uses SameSite=Lax without a CSRF token; add CSRF defence if
   cookie-authenticated mutations expand beyond refresh/logout.
4. Sandbox namespace isolation depends on host user-namespace support; where forbidden
   it falls back to in-process controls. Move to a dedicated container/VM pool for
   production, or keep `SANDBOX_MODE=disabled` (the ₹0 free-tier setting).
5. Local filesystem resume storage; move to S3-compatible private storage for scale.
6. Registration duplicate-email 409 enumerates accounts (rate-limited, documented).
7. No malware scanning of uploads yet; add AV scanning in the worker before scale.
8. OpenAI/embedding providers are integration-ready but not live-tested without keys.
