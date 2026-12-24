# SupportOps AI

[Executar](#execução) · [Guia em português](#português) · [English](#english) · [Código](supportops.py) · [Testes](tests/)

### Do relato do usuário à decisão de suporte

Execute `python supportops.py --demo` e acompanhe como o impacto do incidente orienta a prioridade e o prazo. Em seguida, confira qual artigo embasa a orientação e quando o chamado precisa de uma pessoa da equipe.

**Local-first service desk · Explainable incident triage · Retrieval-grounded guidance**

A functional portfolio prototype for N1/N2 technical support: turn reported symptoms and business impact into a prioritized ticket, consult a curated knowledge base, escalate critical reports to a human, and track resolution against an explicit SLA. This is a development and learning project, not a production helpdesk.

**Visão geral:** laboratório de suporte N1/N2 com triagem de chamados, busca lexical em base de conhecimento, SLA demonstrativo e revisão humana de incidentes críticos. Sem chamadas a LLM ou APIs pagas.

```mermaid
flowchart LR
  A[Relato do usuário] --> B[Triagem por categoria e impacto]
  B --> C[Prioridade e meta de SLA]
  C --> D[Busca lexical e orientação citada]
  D --> E[Revisão humana e histórico]
  E --> F[(SQLite)]
```

## English

### Business scenario

A remote support team receives inconsistent reports of network, account and integration failures. Manual triage is slow, and unsupported AI recommendations may introduce operational risk. SupportOps demonstrates a reproducible alternative: rules, cited troubleshooting guidance, state history and human approval.

### Run locally (Windows, Linux, macOS)

Python 3.10+; no pip dependencies, cloud accounts or API keys.

```sh
python supportops.py --demo
```

Open **http://127.0.0.1:8080/**. The four sample tickets are synthetic. Without `--demo`, the application starts with an empty database. Use `--database supportops-local.db` for a separate file, `--port 8081` for an alternate port. Local loopback only; never expose this prototype to untrusted networks.

### Walkthrough

1. Review the priority-ordered queue; select a ticket for recommendations, article IDs and activity history.
2. Create a fictional incident, e.g. “API 429 errors” / “Webhook receives HTTP 429” / Team impact.
3. The rules classify the incident as API / P2, calculate an eight-hour resolution target and suggest KB-003.
4. Mark the assistant's guidance helpful or unhelpful. This is explicit feedback, **not validated answer accuracy**.
5. Transition through in-progress, escalation or resolution; supply a reason.
6. Review the dashboard: active, escalated, overdue unresolved, resolved within SLA, and feedback totals.

### Retrieval and limitations

Explicit security indicators such as phishing or malware take precedence over routine symptoms. This is a conservative keyword rule, not contextual threat detection; a human should review possible false positives.

The assistant uses an offline, deterministic retrieval pipeline:

1. Normalize Portuguese/English tokens and score knowledge articles (keyword overlap plus a category weight).
2. Rank and return up to two source IDs and scores. The top article supplies fixed, curated steps.
3. Compose a source-grounded response; abstain and ask for human review when nothing matches.

This is a **retrieval-augmented prototype with extractive/template generation**, not a trained classifier, embeddings-based search, autonomous agent, or a validated generative LLM RAG system. It cannot independently diagnose a network, integrate with corporate systems, execute remediation, or establish that guidance is appropriate. Source scores are heuristic, not calibrated confidence. Corporate policy and human expertise take precedence.

### API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application and DB check |
| GET | `/api/tickets` | Latest 200 tickets, ordered P1 to P4 |
| POST | `/api/tickets` | Create and classify |
| GET | `/api/tickets/{id}` | Detail, suggestion, history, feedback |
| POST | `/api/tickets/{id}/status` | Validated state transition and reason |
| POST | `/api/tickets/{id}/feedback` | Latest helpfulness rating and history |
| GET | `/api/stats` | SLA and operational aggregates |
| GET | `/api/summary` | Counts by category and priority, no ticket text |
| GET | `/api/kb` | Synthetic knowledge base |

Example request in Bash:

```sh
curl -H 'Content-Type: application/json' http://127.0.0.1:8080/api/tickets \
  -d '{"title":"API 429","description":"The webhook receives HTTP 429","impact":"team"}'
```

In PowerShell: use `Invoke-RestMethod -Method Post`, a JSON body, and `-ContentType application/json`.

See [API examples](docs/API.md), [architecture](docs/ARCHITECTURE.md), [security](SECURITY.md), [decision record](docs/ADR-001.md), [roadmap and validation](docs/ROADMAP.md), and [interview guide](INTERVIEW_GUIDE.md).

### Verification

```sh
python -m unittest discover -s tests -v
node --check static/app.js  # optional, if Node.js is installed
```

Run the tests to reproduce the classification, SQLite aggregation, state transitions and HTTP checks. Docker is optional; no production availability or performance guarantee is made.

### Container (optional)

```sh
docker compose up --build
```

The compose configuration publishes port 8080 **only on host loopback** with a named SQLite data volume. Docker is optional and the configuration needs independent verification before use.

## Português

### Objetivo

Protótipo funcional de suporte técnico remoto. Classifica chamados por categoria e impacto utilizando regras explícitas; prioriza incidentes, consulta uma base sintética, sugere passos rastreáveis, registra histórico e mede SLA. Incidentes P1 são escalonados automaticamente para revisão humana — não há execução automática de comandos.

### Execução

Requer apenas Python 3.10 ou superior:

```sh
python supportops.py --demo
```

Acesse **http://127.0.0.1:8080/**. Crie chamados exclusivamente fictícios. O banco SQLite local é criado automaticamente. A interface e os procedimentos de demonstração estão em inglês, com termos de busca bilíngues, para praticar comunicação técnica internacional.

### Funcionalidades e limites

- Triagem de rede, contas, APIs, segurança, equipamentos, software e categoria desconhecida.
- Impacto de usuário, equipe ou organização; metas demonstrativas de resolução P1 = 4h, P2 = 8h, P3 = 24h, P4 = 72h. Contagem de horas corridas, sem calendário comercial.
- Base de seis artigos sintéticos, busca lexical, identificadores de fontes e resposta baseada no artigo selecionado. **Não é RAG semântico com LLM**.
- Fila, detalhes, transições de estado e motivo, histórico e avaliação humana das respostas.
- API JSON e indicadores calculados a partir dos registros locais.
- Interface responsiva sem dependências de CDN ou ferramentas pagas.
- Não possui autenticação multiusuário, RBAC, gestão de dados pessoais, integrações externas, SLA contratual, alta disponibilidade, avaliação clínica/jurídica ou blindagem contra ameaças de produção.
- Para validar: `python -m unittest discover -s tests -v` e `node --check static/app.js`. A suíte inclui testes de triagem, persistência, SLA, indicadores agregados e HTTP local.

### Aprendizagem e empregabilidade

Projeto de desenvolvimento assistido por IA que demonstra a implementação de conceitos relevantes a suporte N1/N2, troubleshooting de APIs, operações, resolução de incidentes, Python, SQL e documentação. Não comprova experiência produtiva nessas tecnologias. Consulte [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) e [AI_USAGE.md](AI_USAGE.md).

**Status:** functional MVP / protótipo educacional local. MIT License.

### Indicadores para suporte N2

A consulta `GET /api/summary` agrupa chamados por categoria e prioridade diretamente no SQLite. Permite acompanhar volume, pendências, atrasos e resoluções no SLA sem retornar títulos, descrições ou identificadores. Consulte [API](docs/API.md) para reproduzir.

A classificação prioriza indícios explícitos de segurança e encaminha P1 para revisão humana. Esquecimento de senha, isoladamente, segue para a categoria de acesso. Regras de palavras-chave são heurísticas, não diagnóstico de incidente.

**Evolução aberta / Open enhancement:** [integração opcional de modelo local — issue #1](https://github.com/Rafaelvsmarques/supportops-ai/issues/1). A busca lexical atual funciona sem modelo generativo; a integração futura não é apresentada como entregue.

### Experimento opcional de modelo local

[local_model.py](local_model.py) acrescenta uma opção CLI desabilitada por padrão para seleção de fonte entre artigos recuperados. `python local_model.py --self-test` (4 testes locais aprovados, modelo simulado). `python local_model.py "DNS" "VPN connection" --impact team` mantém o baseline; `--model NOME_INSTALADO` usa exclusivamente Ollama local em 127.0.0.1:11434, com limite de contexto, saída e timeout. Não baixa modelos. Respostas fora do esquema e referências não listadas voltam ao baseline; os passos vêm dos artigos, não do LLM, e exigem revisão humana. O modelo real e a avaliação rotulada ainda não foram executados; issue #1 permanece aberta.
