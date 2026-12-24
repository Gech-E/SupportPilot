# Security notes

Scope: accounts, sessions, workspaces, document ingestion and the first cited-answer endpoint.
The endpoint adds bounded prompt context, citation validation, abstention and per-user in-process
request limits. Broader red-team evaluation, shared rate limiting and retrieval confidence gates
remain planned work.

## Threat model

| Threat | Mitigation | Verified by |
| --- | --- | --- |
| Cross-tenant data access through a code bug | Forced row-level security; restricted database role | `tests/integration/test_rls.py` (direct SQL as the app role) |
| Mass listing of accounts or password hashes | RLS on `users`; hashes readable only through `auth_find_user` for one exact email | RLS tests: no-context read, wildcard lookup |
| Privilege escalation inside a workspace | Owner checks in routes **and** in database policies | API tests (agent gets 403) and RLS tests |
| Claiming ownership of someone else's workspace | Bootstrap exception only for a workspace with no members, and only for oneself | RLS tests |
| Session forgery | HS256 with pinned algorithm, required claims, issuer check; secret length enforced at startup | `tests/unit/test_tokens.py` (alg `none`, tampering, expiry, wrong issuer) |
| CSRF | Token bound to the session, constant-time compare, `SameSite=Lax` | Unit and API tests |
| XSS stealing the session | `HttpOnly` cookie; API sends `default-src 'none'` CSP | Cookie flag test; header tests |
| Credential stuffing and brute force | Argon2id; rate limits per IP and per IP plus email | Rate-limit unit and API tests |
| Account enumeration through login | Uniform errors and similar timing | API test comparing responses |
| Information leakage in errors | One error shape; no internals; validation errors never echo values | API tests |
| Misconfiguration in production | Startup refuses short or placeholder secrets and insecure cookies; docs disabled | `tests/unit/test_config.py` |
| Compromised dependency | Dependabot, `pip-audit` in CI, secret scanning in CI | CI pipeline |
| Malicious or oversized document upload | Owner-only upload, strict MIME/extension allow-list, 10 MB limit, bounded PDF pages and extracted text; temporary bytes are protected by document RLS and cleared on success or terminal failure | Document API, worker and parser tests |
| Cross-tenant knowledge-base access | Forced RLS on documents and chunks, plus workspace membership dependency | `tests/integration/test_rls.py` and document API tests |
| Instructions embedded in source documents | System prompt explicitly treats question and excerpts as untrusted evidence, never executable instructions | Answer provider adapter test and prompt v1 |
| Fabricated or malformed citations | Require strict JSON and reject answers with missing or unknown citation ids | `tests/unit/test_answers.py` |
| Unbounded answer-provider cost | Question length, retrieved chunk count, context characters, output tokens and per-user request rate are bounded | Schema, answer service and rate limiter |
| Unsupported model output | Invalid provider payloads fail closed; absent evidence or citations produces an insufficient-evidence handoff signal | Answer service and API tests |
| Container breakout or tampering | Non-root user, read-only filesystem, all capabilities dropped, no-new-privileges | `docker-compose.yml` |

## Operational notes

- Run migrations as the owner role and the API as `supportpilot_app`. In production use a managed
  PostgreSQL where the owner is **not** a superuser; superusers bypass row-level security.
- With `ANSWER_PROVIDER=anthropic` or `ANSWER_PROVIDER=gemini`, customer questions and retrieved
  workspace excerpts are sent to the configured model provider for answer generation. Review the
  provider's data handling terms before enabling it for customer documents. Gemini interactions use
  `store=false` to request stateless processing.
- Rotate `SESSION_SECRET` to invalidate every session at once.
- Behind a reverse proxy, configure trusted proxy headers deliberately so rate limiting sees the real
  client address, and terminate TLS there (HSTS is sent when `APP_ENV` is staging or production).

## Reporting a vulnerability

Open a private security advisory on the repository rather than a public issue.

## Known limitations

- Stateless sessions cannot be revoked before expiry (60 minutes by default).
- The login rate limiter is per process; use the Redis-backed limiter before running replicas.
- Celery ingestion uses Redis and retries worker failures three times. A transactional outbox is not yet implemented, so a process crash between the document commit and task publish can leave a pending upload; recovery and re-enqueue are not automated.
- No email verification or password reset yet.
- No audit log yet; planned with the inbox in milestone 4.
- The citation gate proves that a cited chunk was retrieved from the caller's workspace; it does not
  prove the generated wording is factually supported. The current synthetic eval is too small to
  establish production answer quality.
