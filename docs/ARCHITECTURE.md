# Architecture / Arquitetura

```mermaid
flowchart LR
    UI["Browser dashboard"] -->|"JSON / HTTP (loopback)"| API["ThreadingHTTPServer"]
    API --> T["Ticket lifecycle"]
    T --> DB[("SQLite: tickets, history, feedback")]
    T --> C["Deterministic classification / SLA"]
    API --> R["Lexical retrieval"]
    KB["Curated synthetic knowledge base"] --> R
    R --> S["Source-grounded extractive suggestion"]
    S --> UI
    UI --> H["Human review, feedback, escalation"]
    H --> API
```

No external process, API, model, credentials, network dependency or orchestration service is required. All API requests obtain their own SQLite connection. Parameterized statements prevent query injection; a write lock serializes ticket state transitions. History events and mutations are committed in one transaction. The dashboard computes its aggregate displays from API responses, and uses DOM text APIs rather than interpolating HTML.

## Domain model

- `tickets`: incident facts, classification, impact, priority, status, UTC timestamps and deadline.
- `history`: chronological transition and feedback records, foreign-key linked to tickets.
- `feedback`: one current helpfulness rating per ticket (history retains updates).
- Knowledge articles: constant curated data structures, independent of the ticket database.

Priority targets are prototype defaults (not contractual). All timestamps are UTC; the interface formats them in the viewer's locale.

## Verification strategy

Unit tests cover classification, retrieval sorting / abstention, human escalation and transitions. Persistence and SLA calculation are exercised against private temporary SQLite databases. HTTP integration tests start a real local server and exercise endpoint requests, validation, security headers and static resources. The tests do not depend on external networks.
