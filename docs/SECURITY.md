# Security
Copyright © 2026 Superimpose Technology Private Limited.

| Area | Control |
|---|---|
| Passwords | scrypt (N=2^14,r=8,p=1) with per-user salt; minimum length 10; constant-time compare |
| Sessions | HttpOnly, SameSite=Strict, Secure (production) cookie; HMAC-SHA256 signed; expiry; per-user `session_version` revokes sessions on password change/disable/role change |
| Brute force | per-account lockout (default 5 failures → 15 min); uniform error for unknown users; add IP rate limits at the load balancer |
| CSRF | state-changing requests require `X-Requested-With: gmep`; no CORS is exposed |
| Authorisation | server-side role checks on every route; attempts/results visible only to their owner; draft images hidden from candidates |
| Answer key | never sent during an attempt; only in the post-submission review |
| Uploads | PDF magic check, size and page limits, parsed in a worker; stored under random names; path traversal blocked |
| Headers | CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, `Cache-Control: no-store` on the API |
| Errors | unexpected errors return a generic 500; details only in logs |
| Config | production start-up validation (secret, DB, cookies, inline jobs); `/docs` disabled in production |
| SQL | SQLAlchemy parameterised queries; DB statement timeout |

## Operator checklist
HTTPS everywhere; unique strong `GMEP_SECRET_KEY`; restrict `GMEP_ALLOWED_HOSTS`; keep the DB private to the network; do not commit `.env*`; back up and encrypt volumes; patch base images monthly; run `pip list --outdated` / vulnerability scans in CI.

## Not included
Email verification, password reset by email, MFA/SSO. Place the portals behind your identity-aware proxy if SSO is required. Report vulnerabilities to Superimpose Technology Private Limited security contact.
