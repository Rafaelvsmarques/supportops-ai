# Roadmap and evaluation / Roteiro e avaliação

## Delivered
- Deterministic classification and impact-driven priority.
- Six fictional knowledge articles, ranked retrieval, fixed source-grounded generation and abstention.
- SQLite persistence, ticket state machine, activity history, accountability notes, feedback.
- Local dashboard and REST API, SLA metrics, validation, HTTP tests.
- Documentation and CI/container configuration.

## Prioritized backlog

| Horizon | Task | Acceptance |
|---|---|---|
| 7–15 days | Owner reviews rules and code; exercises synthetic incidents | Can explain every endpoint, SLA and retrieval example |
| 30 days | Curated labelled triage and retrieval dataset | Measure per-category accuracy and source recall against human labels |
| 60 days | Role-based access, authentication, migration to a production framework | Permission tests, threat model, security review |
| 90 days | Optional local model and semantic search adapter | Compare answer relevance, groundedness, latency, abstention; no safety regression |
| 180–365 days | Staging integration and supervised pilot | Authorized synthetic or appropriately governed data, evaluated operational value |

## Evaluation approach
Construct a held-out fictional incident set with an expected category, priority and article ID per incident. Compare predicted and expected classification, precision/recall on critical incidents, article recall@2, rate of abstention, and human-reviewed answer correctness. The existing helpfulness counts measure user feedback, not accuracy. No benchmark or pilot results are asserted.

## Commercial hypothesis
A small remote support team could benefit from consistent triage and access to reviewed runbooks. A possible offer is implementation and customization of internal workflows or a hosted service after reviewing privacy, reliability and SLA obligations. No market demand, revenue, customers, cost savings, or expected return have been validated. Evaluate through interviews and a consented prototype pilot; compare established helpdesk and knowledge-management products before investing.
