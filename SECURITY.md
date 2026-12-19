# Security policy

This is an educational, **single-user loopback** prototype. Do not expose the service publicly or enter real cases, customer names, passwords, access tokens, private documents, credentials or logs containing personal information.

Implemented defensive controls:
- SQLite parameterized queries, input validation, body-size limit, status transition whitelisting.
- Local Host restriction, browser origin check, no CORS, restrictive CSP, frame-denial and no-cache headers.
- Safe DOM text rendering, source articles curated in code, no external LLM or command execution.
- Basic structured method/status request logs without request bodies.
- No sensitive data committed, and SQLite files ignored in Git.

Limitations: no authentication or authorization, no encryption at rest or HTTPS, no request rate limiting, no immutable audit ledger, no retention/deletion policy, no protection against direct local callers, no concurrency/load testing beyond functional tests, no formal vulnerability assessment. Bind only to loopback; container binding 0.0.0.0 is for internal container use with loopback-only port publishing. Host-header checks reduce DNS-rebinding risk but do not constitute authentication.

Prompt injection: the retriever treats incident text as tokens; it cannot follow embedded instructions or call tools. This does not guarantee future model integrations will be safe. A generative model would need a separate threat model, grounding checks, authorization boundaries and evaluation.

Report vulnerabilities by opening a private contact channel with the repository owner; do not include real credentials or private data in a public issue.
