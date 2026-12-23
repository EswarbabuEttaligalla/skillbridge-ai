# Security fixes 2026-12-24 — status and remaining limitations

Fixed (regression-tested): college-admin deactivating platform admin;
resume extraction CPU DoS cap + per-user upload/reprocess rate limit;
institution-scoped community access; assessment expiry on next/finish;
assessment cherry-pick (finish now requires all requested questions
answered unless the question pool is exhausted); SMTP STARTTLS verified
context; ENVIRONMENT normalisation.

## NOT fixed: assessment-verified proficiency farming (HIGH, design)
The question bank is small/fixed, explanations are disclosed after
completion, retakes keep best-ever proficiency with no decay, and one
answered question can evidence a skill. Verified proficiency is
therefore a preparation signal, not a proctored credential.
Pilot mitigation: present verified proficiency only as preparation
readiness; do not use it for placement shortlisting or high-stakes
decisions; supervise/cohort-compare pilot assessments; planned
remediation is a larger rotating bank, >=3 questions per skill,
explanation withholding across retakes, and proficiency decay.

## NOT proven resolved: per-IP rate limits behind proxies (conditional)
Auth/sensitive/refresh limits key on request.client.host. Uvicorn is
started without --forwarded-allow-ips, so it trusts X-Forwarded-For
only from loopback; behind Vercel rewrite + Render proxy the client
host may be a shared proxy address, collapsing users into one bucket
(availability risk), while per-account failed-login throttling still
applies. Trusting forwarded headers from all peers would let direct
callers spoof IPs and bypass limits, so it was NOT enabled.
Exact production verification needed: from two distinct public IPs,
trigger auth requests and confirm separate buckets (or inspect Render
logs for distinct client hosts); only then set forwarded-allow-ips to
the verified proxy range. Until evidenced, treat as unresolved.
