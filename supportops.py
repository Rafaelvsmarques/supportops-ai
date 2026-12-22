"""Local-first helpdesk triage and retrieval-grounded support assistant."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import re
import sqlite3
import unicodedata
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("supportops")
PRIORITIES = {"P1": 4, "P2": 8, "P3": 24, "P4": 72}
STATUSES = ("open", "in_progress", "escalated", "resolved")
TRANSITIONS = {
    "open": {"in_progress", "escalated", "resolved"},
    "in_progress": {"escalated", "resolved"},
    "escalated": {"in_progress", "resolved"},
    "resolved": {"open"},
}
CATEGORIES = {
    "security": "phishing ransomware malware compromised ataque vazamento suspeito suspeita fraud fraude",
    "network": "dns vpn wifi wireless rede internet conectividade network connection disconnected",
    "account": "login autenticação authentication senha password acesso mfa bloqueado credentials",
    "api": "api webhook integração integration erro http timeout token 401 403 429 500 503",
    "hardware": "printer impressora notebook computador disco hardware storage disk",
    "software": "software aplicativo application travamento atualização erro instalação",
}

# Base de conhecimento fictícia e limitada; o conteúdo nunca é interpretado como instrução.
KB = [
    {
        "id": "KB-001", "category": "network", "title": "VPN and connectivity / VPN e conectividade",
        "keywords": "vpn dns internet rede connectivity remote conexão timeout",
        "steps": ["Confirm the reported scope and whether ordinary internet access works.",
                  "Collect timestamp, client error and VPN gateway status; do not request passwords.",
                  "Compare DNS resolution and client configuration against the approved runbook."],
        "escalation": "Escalate to network operations if multiple users are affected or the gateway is unavailable.",
    },
    {
        "id": "KB-002", "category": "account", "title": "Login and MFA / Acesso e MFA",
        "keywords": "login senha password mfa authentication conta bloqueada 401 acesso",
        "steps": ["Confirm identity through the approved helpdesk procedure.",
                  "Check account lockout, service status and enrolled MFA methods.",
                  "Use the official recovery flow; never request or collect passwords or MFA codes."],
        "escalation": "Escalate suspected account takeover to the security team.",
    },
    {
        "id": "KB-003", "category": "api", "title": "API integration errors / Falhas de integração",
        "keywords": "api webhook http 401 403 429 500 503 token timeout integração erro",
        "steps": ["Capture the correlation ID, status code and timestamp with secrets redacted.",
                  "Check endpoint configuration and provider status. Inspect auth scopes for 401/403.",
                  "For 429 respect Retry-After; retry only safe/idempotent requests with bounded backoff."],
        "escalation": "Escalate after recurring 5xx failures or exhausted approved recovery steps.",
    },
    {
        "id": "KB-004", "category": "security", "title": "Suspicious email / Mensagem suspeita",
        "keywords": "phishing ransomware malware suspeito email compromised credenciais vazamento",
        "steps": ["Do not open links or attachments. Follow the organization's reporting channel.",
                  "Preserve relevant timestamps and indicators without forwarding sensitive content.",
                  "Request authorized containment guidance from security operations."],
        "escalation": "Escalate promptly to security; do not run remediation commands from the assistant.",
    },
    {
        "id": "KB-005", "category": "hardware", "title": "Printer and workstation / Impressora e estação",
        "keywords": "printer impressora notebook computador hardware disco disk storage",
        "steps": ["Determine whether the issue is isolated to a workstation or shared device.",
                  "Check approved device status, queue and connectivity without deleting user files.",
                  "Record the error and asset identifier in the organization's inventory system."],
        "escalation": "Escalate suspected hardware failure or physical safety risk.",
    },
    {
        "id": "KB-006", "category": "software", "title": "Application stability / Estabilidade de aplicações",
        "keywords": "software aplicativo application crash travamento instalação atualização",
        "steps": ["Record application version and steps to reproduce.",
                  "Check the official status page and known issues for that version.",
                  "Use approved recovery steps and preserve user work before restarting."],
        "escalation": "Escalate repeatable defects with reproduction notes to application support.",
    },
]

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS tickets (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
  impact TEXT NOT NULL CHECK(impact IN ('single','team','organization')),
  category TEXT NOT NULL, priority TEXT NOT NULL,
  status TEXT NOT NULL, created_at TEXT NOT NULL, due_at TEXT NOT NULL,
  resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
  event TEXT NOT NULL, detail TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
  ticket_id INTEGER PRIMARY KEY REFERENCES tickets(id),
  helpful INTEGER NOT NULL CHECK (helpful IN (0,1)), at TEXT NOT NULL
);
"""

class ValidationError(ValueError):
    pass


class NotFoundError(LookupError):
    pass


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def words(value: str) -> set[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]+", folded))


def classify(title: str, description: str, impact: str) -> tuple[str, str]:
    """Deterministic classification; tie order favors human security review."""
    tokens = words(title + " " + description)
    # Indícios explícitos de incidente prevalecem sobre sintomas comuns de API ou login.
    # Uma simples troca de senha, por outro lado, não deve abrir um chamado P1.
    alertas = words("phishing ransomware malware compromised ataque vazamento fraude fraud")
    if tokens & alertas:
        return "security", "P1"
    scores = [(len(tokens & words(v)), k) for k, v in CATEGORIES.items()]
    top = max(score for score, _ in scores)
    category = next((k for score, k in scores if score == top), "other") if top else "other"
    priority = (
        "P1" if impact == "organization" or category == "security"
        else "P2" if impact == "team"
        else "P3" if category != "other"
        else "P4"
    )
    return category, priority


def retrieve(query: str, category: str, limit: int = 2) -> list[dict]:
    """Lexical retrieval with transparent overlap ranking and source IDs."""
    tokens = words(query)
    hits = []
    for article in KB:
        # Em segurança, prefira orientação de contenção autorizada a um runbook genérico.
        if category == "security" and article["category"] != "security":
            continue
        overlap = len(tokens & words(article["keywords"]))
        score = overlap + (2 if category == article["category"] else 0)
        if score:
            hits.append((score, article["id"], article))
    hits.sort(key=lambda a: (-a[0], a[1]))
    return [{**article, "score": score} for score, _, article in hits[:limit]]


def suggest(title: str, description: str, category: str) -> dict:
    """Generate a constrained source-grounded answer without a language model."""
    hits = retrieve(title + " " + description, category)
    if not hits:
        return {"mode": "retrieval-assisted", "sources": [], "steps": [],
                "summary": "No matching article. Request human review; do not guess a remedy.",
                "escalation": "Human triage required."}
    best = hits[0]
    return {"mode": "retrieval-assisted", "summary": f"Review {best['id']}: {best['title']}.",
            "steps": best["steps"], "escalation": best["escalation"],
            "sources": [{"id": h["id"], "title": h["title"], "score": h["score"]} for h in hits]}


def clean_str(data: dict, key: str, maximum: int, minimum: int = 1) -> str:
    raw = data.get(key)
    if not isinstance(raw, str) or not minimum <= len(raw.strip()) <= maximum:
        raise ValidationError(f"{key} must contain {minimum}–{maximum} characters")
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationError(f"{key} must contain valid Unicode text") from exc
    return raw.strip()


class Store:
    def __init__(self, database: str):
        self.database = str(database)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.database, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _get(self, conn: sqlite3.Connection, ticket_id: int) -> dict:
        row = conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise NotFoundError("Ticket not found")
        ticket = dict(row)
        ticket["history"] = [dict(r) for r in conn.execute(
            "SELECT event, detail, at FROM history WHERE ticket_id=? ORDER BY id", (ticket_id,)
        )]
        ticket["suggestion"] = suggest(ticket["title"], ticket["description"], ticket["category"])
        rating = conn.execute("SELECT helpful FROM feedback WHERE ticket_id=?", (ticket_id,)).fetchone()
        ticket["feedback"] = None if rating is None else bool(rating["helpful"])
        return ticket

    def create(self, data: dict) -> dict:
        title = clean_str(data, "title", 120, 3)
        description = clean_str(data, "description", 2000, 5)
        impact = data.get("impact")
        if impact not in ("single", "team", "organization"):
            raise ValidationError("Invalid impact")
        category, priority = classify(title, description, impact)
        created = now_utc()
        status = "escalated" if priority == "P1" else "open"
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO tickets(title,description,impact,category,priority,status,created_at,due_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (title, description, impact, category, priority, status, iso(created),
                 iso(created + timedelta(hours=PRIORITIES[priority]))),
            )
            ticket_id = cur.lastrowid
            conn.execute("INSERT INTO history(ticket_id,event,detail,at) VALUES(?,?,?,?)",
                         (ticket_id, "created", f"Classified as {category} / {priority}; status {status}", iso(created)))
            return self._get(conn, ticket_id)

    def get(self, ticket_id: int) -> dict:
        with self.connect() as conn:
            return self._get(conn, ticket_id)

    def list(self) -> list[dict]:
        with self.connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM tickets ORDER BY priority,id DESC LIMIT 200")]

    def transition(self, ticket_id: int, data: dict) -> dict:
        status = data.get("status")
        note = clean_str(data, "note", 500, 3)
        if status not in STATUSES:
            raise ValidationError("Invalid status")
        moment = iso(now_utc())
        with self.connect() as conn:
            # Adquira um bloqueio de escrita para evitar concorrência na atualização de estado.
            conn.execute("BEGIN IMMEDIATE")
            previous = self._get(conn, ticket_id)["status"]
            if status not in TRANSITIONS[previous]:
                raise ValidationError(f"Transition from {previous} to {status} is not allowed")
            conn.execute("UPDATE tickets SET status=?,resolved_at=? WHERE id=?",
                         (status, moment if status == "resolved" else None, ticket_id))
            conn.execute("INSERT INTO history(ticket_id,event,detail,at) VALUES(?,?,?,?)",
                         (ticket_id, "status_changed", f"{previous} → {status}: {note}", moment))
            return self._get(conn, ticket_id)

    def rate(self, ticket_id: int, data: dict) -> dict:
        helpful = data.get("helpful")
        if type(helpful) is not bool:
            raise ValidationError("helpful must be boolean")
        with self.connect() as conn:
            self._get(conn, ticket_id)
            moment = iso(now_utc())
            conn.execute("INSERT INTO feedback(ticket_id,helpful,at) VALUES(?,?,?) "
                         "ON CONFLICT(ticket_id) DO UPDATE SET helpful=excluded.helpful,at=excluded.at",
                         (ticket_id, int(helpful), moment))
            conn.execute("INSERT INTO history(ticket_id,event,detail,at) VALUES(?,?,?,?)",
                         (ticket_id, "feedback", "helpful" if helpful else "not helpful", moment))
            return self._get(conn, ticket_id)

    def stats(self) -> dict:
        with self.connect() as conn:
            moment = iso(now_utc())
            rows = conn.execute("SELECT status,priority,due_at,resolved_at FROM tickets").fetchall()
            resolved = [r for r in rows if r["status"] == "resolved"]
            open_items = [r for r in rows if r["status"] != "resolved"]
            rated = conn.execute("SELECT COUNT(*) AS total,COALESCE(SUM(helpful),0) AS positive FROM feedback").fetchone()
            return {
                "total": len(rows), "active": len(open_items),
                "escalated": sum(r["status"] == "escalated" for r in rows),
                "overdue": sum(r["due_at"] < moment for r in open_items),
                "resolved": len(resolved),
                "resolved_within_sla": sum(r["resolved_at"] <= r["due_at"] for r in resolved),
                "feedback_total": rated["total"], "feedback_helpful": rated["positive"],
            }

    def summary_by_category(self) -> list[dict]:
        """Contagens agregadas para análise operacional, sem conteúdo dos chamados."""
        with self.connect() as conn:
            # Uma mesma referência de tempo para todos os grupos evita divergência no SLA.
            reference = iso(now_utc())
            rows = conn.execute("""
                SELECT category, priority, COUNT(*) AS total,
                       SUM(CASE WHEN status != 'resolved' THEN 1 ELSE 0 END) AS active,
                       SUM(CASE WHEN status != 'resolved' AND due_at < ?
                                THEN 1 ELSE 0 END) AS overdue,
                       SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved,
                       SUM(CASE WHEN status = 'resolved' AND resolved_at <= due_at
                                THEN 1 ELSE 0 END) AS resolved_within_sla
                FROM tickets
                GROUP BY category, priority
                ORDER BY priority, category
            """, (reference,))
            return [dict(row) for row in rows]

    def demo(self):
        if self.stats()["total"]:
            return
        for title, body, impact in [
            ("VPN disconnected", "Remote employees report VPN timeout and DNS errors.", "team"),
            ("Suspected phishing email", "A user received suspicious email asking for credentials.", "single"),
            ("API returns 429", "Webhook integration triggered rate limit errors.", "single"),
            ("Printer queue stalled", "Printer is offline for a single workstation.", "single"),
        ]:
            self.create({"title": title, "description": body, "impact": impact})


class Handler(BaseHTTPRequestHandler):
    server_version = "SupportOps/0.1"
    sys_version = ""
    store: Store

    def log_message(self, _format, *args):
        # Não registre caminhos completos, conteúdo dos chamados ou credenciais nos logs.
        pass

    def respond(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)
        LOG.info(json.dumps({"method": self.command, "status": status}))

    def send_json(self, data, status=200):
        self.respond(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def read_json(self) -> dict:
        # Rejeite alterações vindas de outras origens; CORS permanece desabilitado.
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + self.headers.get("Host", ""):
            raise ValidationError("Cross-origin requests not accepted")
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise ValidationError("Content-Type must be application/json")
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValidationError("Invalid body length") from exc
        if not 1 <= size <= 16384:
            raise ValidationError("Request body must be 1–16384 bytes")
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise ValidationError("Incomplete request body")
        # PT-BR: Inteiros JSON acima do limite do Python também levantam ValueError.
        # EN: JSON integers above Python's conversion limit also raise ValueError.
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError) as exc:
            raise ValidationError("Malformed JSON") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON object required")
        return data

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch()

    def dispatch(self):
        try:
            # Rejeite valores arbitrários de Host para reduzir risco local de DNS rebinding.
            host = self.headers.get("Host", "")
            allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            if self.server.server_port == 80:
                allowed.update({"127.0.0.1", "localhost"})
            if host not in allowed:
                raise ValidationError("Only local Host headers are accepted")
            try:
                path = urlsplit(self.path).path
            except ValueError as exc:
                raise ValidationError("Invalid request target") from exc
            if self.command == "GET":
                static = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
                          "/app.js": ("app.js", "application/javascript")}
                if path in static:
                    name, mime = static[path]
                    return self.respond(200, (ROOT / "static" / name).read_bytes(), mime + "; charset=utf-8")
                if path == "/api/tickets":
                    return self.send_json(self.store.list())
                if path == "/api/stats":
                    return self.send_json(self.store.stats())
                if path == "/api/summary":
                    return self.send_json(self.store.summary_by_category())
                if path == "/api/kb":
                    return self.send_json(KB)
                if path == "/health":
                    self.store.stats()
                    return self.send_json({"status": "ok"})
                match = re.fullmatch(r"/api/tickets/(\d{1,12})", path)
                if match:
                    return self.send_json(self.store.get(int(match.group(1))))
            elif self.command == "POST":
                if path == "/api/tickets":
                    return self.send_json(self.store.create(self.read_json()), HTTPStatus.CREATED)
                match = re.fullmatch(r"/api/tickets/(\d{1,12})/(status|feedback)", path)
                if match:
                    ticket_id, action = int(match.group(1)), match.group(2)
                    payload = self.read_json()
                    ticket = self.store.transition(ticket_id, payload) if action == "status" else self.store.rate(ticket_id, payload)
                    return self.send_json(ticket)
            return self.send_json({"error": "Not found"}, 404)
        except ValidationError as exc:
            self.send_json({"error": str(exc)}, 400)
        except NotFoundError as exc:
            self.send_json({"error": str(exc)}, 404)
        except (sqlite3.Error, OSError):
            LOG.exception("Request failed")
            self.send_json({"error": "Service unavailable"}, 503)


def create_server(database: str, host="127.0.0.1", port=8080, demo=False):
    store = Store(database)
    if demo:
        store.demo()

    # Um repositório por servidor; cada requisição obtém sua própria conexão SQLite.
    bound_handler = type("BoundHandler", (Handler,), {"store": store})
    return ThreadingHTTPServer((host, port), bound_handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="supportops.db")
    parser.add_argument("--host", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1",
                        help="Loopback by default. 0.0.0.0 only for container-local use.")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--demo", action="store_true", help="Seed four synthetic tickets in an empty database")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    server = create_server(args.database, args.host, args.port, args.demo)
    print(f"SupportOps dashboard: http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
