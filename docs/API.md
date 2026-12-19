# REST API reference

Base URL: `http://127.0.0.1:8080`. JSON UTF-8. Mutations require `Content-Type: application/json`. The server limits request bodies to 16KiB and accepts local Host headers only.

## Create

`POST /api/tickets`

```json
{"title":"VPN disconnected","description":"Remote user sees a VPN timeout","impact":"single"}
```

Fields: title 3–120 characters, description 5–2,000, impact one of `single`, `team`, `organization`. Response 201 includes ID, category, priority, timestamps, status, history, feedback and suggestion. Timestamps are UTC ISO-8601.

## Status changes

`POST /api/tickets/1/status`

```json
{"status":"in_progress","note":"Network status investigation started"}
```

Allowed transitions:

- open → in_progress, escalated, resolved
- in_progress → escalated, resolved
- escalated → in_progress, resolved
- resolved → open

The reason is required (3–500 characters). Reopening clears the resolved timestamp but retains the original SLA deadline and history.

## Feedback

`POST /api/tickets/1/feedback`

```json
{"helpful":true}
```

A JSON boolean is mandatory. The latest score is counted once per ticket; each submission is recorded in activity history.

## Other endpoints

- `GET /api/tickets`: priority-ordered latest 200.
- `GET /api/tickets/1`: ticket detail, retrieved recommendation and activity history.
- `GET /api/stats`: total, active, escalated, overdue, resolved, resolved_within_sla, feedback_total, feedback_helpful.
- `GET /api/summary`: aggregate counts by category and priority, without titles, descriptions or ticket IDs.
- `GET /api/kb`: source article structures (source ID, keywords, steps, escalation).
- `GET /health`: database-backed liveness response.

400: invalid payload or local-request policy violation. 404: missing endpoint or ticket. 503: SQLite or filesystem error; logs have diagnostic detail. 200/201: success.

No CORS, external integration, authentication or contractual SLA. Run on trusted local loopback only. Do not use real incident or customer data.

## Consulta de indicadores / Operational summary

`GET /api/summary` retorna uma lista de grupos presentes no SQLite, ordenada por prioridade e categoria. Cada grupo contém `category`, `priority`, `total`, `active`, `overdue`, `resolved` e `resolved_within_sla`. Chamados reabertos voltam à contagem de ativos; uma base vazia retorna `[]`.

```sh
curl http://127.0.0.1:8080/api/summary
```

No text, IDs or history are included. This aggregation is suitable for a synthetic dashboard exercise, but it is not an anonymization guarantee or a production access control.
