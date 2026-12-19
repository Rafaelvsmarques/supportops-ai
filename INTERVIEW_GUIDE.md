# Technical interview and learning guide / Guia de defesa técnica

## Demonstrate in five minutes

1. Run `python supportops.py --demo`.
2. Select the synthetic P1 security ticket; explain why review is escalated rather than auto-remediated.
3. Create a P2 API issue; inspect KB-003 attribution and SLA deadline.
4. Change the ticket status, read the history and give feedback.
5. Run the automated tests and explain one success and one intentional failure path.

## Questions and answers

**Why SQLite instead of PostgreSQL?** Local single-user development, no extra process, fewer dependencies. Production concurrent writers, migrations, user management and service availability would justify PostgreSQL or a managed service.

**How does triage work?** Lowercase and accent-normalized tokens are compared against fixed category dictionaries. The chosen class, business impact and policy determine priority. The results are explainable but can misclassify unseen wording; P1 needs human review.

**Does the assistant use an LLM?** No. Search finds curated articles by token overlap plus category score; the response extracts their reviewed steps. Real LLM RAG would combine retrieval and validated generation, with grounding tests, tool restrictions and privacy controls.

**What happens when no article matches?** The program abstains, returns no suggested steps and requests a human. It avoids presenting guesses as verified answers.

**How does SLA measurement work?** A demo deadline is set in UTC at creation (4/8/24/72 hours). Open tickets overdue are counted; resolved tickets compare resolution to deadline. It does not implement holidays, business hours, assignment or pauses.

**How are transitions kept consistent?** Whitelisted transitions and parameterized SQL. SQLite write lock ensures state read/update serialization, and the status event is recorded in the same transaction. The log is not immutable forensic evidence.

**How are XSS and SQL injection addressed?** Use textContent when rendering data; parameterized SQLite queries; validate shapes/lengths and serve CSP. Production also needs identity, RBAC, rate limits, TLS, secure deployment and review.

**What exactly did you validate?** 21 automated Python tests, including real localhost HTTP requests; JavaScript syntax check. CI, Docker, browser interactivity, accessibility and performance not executed initially. No claimed uptime or accuracy.

## Practice independently
- Add a synthetic DNS article and a test that ranks it first for a chosen incident.
- Add a new category with Portuguese/English terms; design examples that expose false positives.
- Extend SLA logic for business hours and discuss how time zones affect calculation.
- Implement a labelled retrieval evaluation dataset and measure recall@2 without real incident data.
- Explain how to add authentication, authorization and immutable audit storage before deploying.

## Role alignment
Technical support and integrations: prioritization, HTTP errors, runbooks and escalation. Backend junior: SQLite, REST, tests, state transitions. Applied AI junior: baselines, retrieval, abstention and evaluation. Avoid claiming production-grade AI agents or enterprise deployment: this is a reviewed learning prototype created with AI assistance.

## Honest CV bullet (PT)
Desenvolvimento assistido por IA de protótipo local de service desk em Python/SQLite, com triagem explicável, busca em base de conhecimento sintética, indicadores de SLA e testes automatizados.

## Honest CV bullet (EN)
AI-assisted development of a local Python/SQLite service-desk prototype with explainable incident triage, synthetic knowledge retrieval, SLA metrics and automated tests. Use only after personally reviewing and reproducing the project.
