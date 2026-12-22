from datetime import timedelta
import json
import http.client
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from supportops import (
    Store, ValidationError, NotFoundError, classify, retrieve, suggest,
    create_server, now_utc, iso,
)

class TriageTests(unittest.TestCase):
    def test_portuguese_network(self):
        self.assertEqual(classify("VPN sem conexão", "Falha na rede", "team"), ("network", "P2"))

    def test_security_escalation(self):
        self.assertEqual(classify("Phishing suspeito", "Mensagem estranha", "single"), ("security", "P1"))

    def test_password_reset_is_not_security_incident(self):
        self.assertEqual(classify("Senha esquecida", "Senha precisa ser redefinida", "single"),
                         ("account", "P3"))

    def test_explicit_security_signal_overrides_multiple_api_terms(self):
        title = "Phishing via API"
        description = "Webhook HTTP 401 403 429 500 503 token timeout"
        self.assertEqual(classify(title, description, "single"), ("security", "P1"))
        answer = suggest(title, description, "security")
        self.assertEqual([s["id"] for s in answer["sources"]], ["KB-004"])

    def test_business_impact(self):
        self.assertEqual(classify("App stopped", "The application is down", "organization")[1], "P1")

    def test_unknown_low_priority(self):
        self.assertEqual(classify("Other issue", "Unclear report", "single"), ("other", "P4"))

    def test_retrieval_sorted_and_cited(self):
        results = retrieve("API HTTP 429 timeout", "api")
        self.assertEqual(results[0]["id"], "KB-003")
        answer = suggest("API error", "429 HTTP", "api")
        self.assertTrue(answer["sources"])
        self.assertEqual(answer["sources"][0]["id"], "KB-003")
        self.assertIn("Retry-After", " ".join(answer["steps"]))

    def test_no_results_abstain(self):
        result = suggest("Unclear report", "unknown issue", "other")
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["steps"], [])
        self.assertIn("human review", result["summary"])


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(str(Path(self.tmp.name) / "tickets.db"))

    def create(self):
        return self.store.create({"title": "VPN timeout", "description": "VPN does not connect", "impact": "team"})

    def test_store_persistence(self):
        t = self.create()
        again = Store(self.store.database).get(t["id"])
        self.assertEqual(again["priority"], "P2")
        self.assertEqual(len(again["history"]), 1)

    def test_invalid_input(self):
        with self.assertRaises(ValidationError):
            self.store.create({"title": "", "description": "invalid", "impact": "team"})
        with self.assertRaises(ValidationError):
            self.store.create({"title": "Valid title", "description": "Valid text", "impact": "wrong"})

    def test_transition_and_sla(self):
        t = self.create()
        t = self.store.transition(t["id"], {"status": "in_progress", "note": "Investigating connectivity"})
        t = self.store.transition(t["id"], {"status": "resolved", "note": "Approved runbook completed"})
        self.assertEqual(t["status"], "resolved")
        self.assertEqual(len(t["history"]), 3)
        self.assertEqual(self.store.stats()["resolved_within_sla"], 1)
        t = self.store.transition(t["id"], {"status": "open", "note": "Failure recurred"})
        self.assertIsNone(t["resolved_at"])

    def test_reject_invalid_state(self):
        t = self.create()
        with self.assertRaises(ValidationError):
            self.store.transition(t["id"], {"status": "open", "note": "Invalid transition"})
        self.assertEqual(self.store.get(t["id"])["status"], "open")

    def test_p1_human_escalation(self):
        t = self.store.create({"title": "Potential malware", "description": "Suspected phishing", "impact": "single"})
        self.assertEqual(t["status"], "escalated")
        self.assertEqual(self.store.stats()["escalated"], 1)

    def test_overdue(self):
        t = self.create()
        with self.store.connect() as conn:
            conn.execute("UPDATE tickets SET due_at=? WHERE id=?", (iso(now_utc()-timedelta(hours=1)), t["id"]))
        self.assertEqual(self.store.stats()["overdue"], 1)
        self.store.transition(t["id"], {"status": "resolved", "note": "Service restored late"})
        self.assertEqual(self.store.stats()["overdue"], 0)
        self.assertEqual(self.store.stats()["resolved_within_sla"], 0)

    def test_summary_empty(self):
        self.assertEqual(self.store.summary_by_category(), [])

    def test_summary_aggregates_without_ticket_text(self):
        first, second = self.create(), self.create()
        with self.store.connect() as conn:
            conn.execute("UPDATE tickets SET due_at=? WHERE id=?",
                         (iso(now_utc() - timedelta(hours=1)), first["id"]))
        self.store.transition(second["id"], {"status": "resolved", "note": "Restored service"})
        self.assertEqual(self.store.summary_by_category(), [{
            "category": "network", "priority": "P2", "total": 2,
            "active": 1, "overdue": 1, "resolved": 1, "resolved_within_sla": 1,
        }])
        self.store.transition(second["id"], {"status": "open", "note": "Issue recurred"})
        row = self.store.summary_by_category()[0]
        self.assertEqual((row["active"], row["resolved"], row["resolved_within_sla"]), (2, 0, 0))

    def test_summary_matches_totals_across_groups(self):
        self.create()
        self.store.create({"title": "Malware report", "description": "Suspicious attachment", "impact": "team"})
        rows = self.store.summary_by_category()
        overall = self.store.stats()
        self.assertEqual([r["priority"] for r in rows], ["P1", "P2"])
        for key in ("total", "active", "overdue", "resolved", "resolved_within_sla"):
            self.assertEqual(sum(r[key] for r in rows), overall[key])

    def test_feedback_is_counted_once(self):
        t = self.create()
        self.store.rate(t["id"], {"helpful": True})
        self.store.rate(t["id"], {"helpful": False})
        self.assertEqual(self.store.stats()["feedback_total"], 1)
        self.assertEqual(self.store.stats()["feedback_helpful"], 0)
        self.assertEqual(len(self.store.get(t["id"])["history"]), 3)
        with self.assertRaises(ValidationError):
            self.store.rate(t["id"], {"helpful": 1})

    def test_not_found(self):
        with self.assertRaises(NotFoundError):
            self.store.get(9999)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = create_server(str(Path(cls.tmp.name) / "api.db"), port=0, demo=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()
        cls.tmp.cleanup()

    def request(self, path, data=None, extra_headers=None):
        headers = {"Content-Type": "application/json"}
        headers.update(extra_headers or {})
        req = Request(self.base+path, data=None if data is None else json.dumps(data).encode(), headers=headers)
        try:
            response = urlopen(req, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.load(response)

    def test_health_and_seed(self):
        self.assertEqual(self.request("/health"), (200, {"status": "ok"}))
        status, items = self.request("/api/tickets")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(items), 4)

    def test_full_ticket_workflow(self):
        status, t = self.request("/api/tickets", {"title": "API 503", "description": "Webhook timeout", "impact": "team"})
        self.assertEqual(status, 201)
        self.assertTrue(t["suggestion"]["sources"])
        path = f"/api/tickets/{t['id']}"
        self.assertEqual(self.request(path)[1]["title"], "API 503")
        status, t = self.request(path+"/status", {"status": "resolved", "note": "Provider restored"})
        self.assertEqual(status, 200)
        self.assertEqual(t["status"], "resolved")
        self.assertEqual(self.request(path+"/feedback", {"helpful": True})[1]["feedback"], True)

    def test_http_summary_returns_only_aggregates(self):
        status, rows = self.request("/api/summary")
        self.assertEqual(status, 200)
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(set(row), {"category", "priority", "total", "active", "overdue",
                                        "resolved", "resolved_within_sla"})

    def test_cross_origin(self):
        status, _ = self.request("/api/tickets", {}, {"Origin": "http://example.invalid"})
        self.assertEqual(status, 400)

    def test_dns_rebinding_host_rejected(self):
        self.assertEqual(self.request("/health", extra_headers={"Host": "example.invalid"})[0], 400)

    def test_bad_json(self):
        req = Request(self.base+"/api/tickets", data=b"{ invalid", headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as caught:
            urlopen(req)
        self.assertEqual(caught.exception.code, 400)
        caught.exception.close()

    def test_oversized_json_integer_rejected_without_creating_ticket(self):
        previous = self.request("/api/stats")[1]["total"]
        body = (b'{"title":"Network","description":"VPN failed",'
                b'"impact":"team","unexpected":' + b"9" * 5000 + b"}")
        req = Request(self.base + "/api/tickets", data=body,
                      headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as caught:
            urlopen(req, timeout=3)
        with caught.exception as response:
            self.assertEqual(response.code, 400)
            self.assertEqual(json.load(response), {"error": "Malformed JSON"})
        self.assertEqual(self.request("/api/stats")[1]["total"], previous)

    def test_malformed_request_target_returns_json_error(self):
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=3) as client:
            host = f"127.0.0.1:{self.server.server_port}"
            client.sendall(f"GET http://[ HTTP/1.0\r\nHost: {host}\r\n\r\n".encode("ascii"))
            response = http.client.HTTPResponse(client)
            try:
                response.begin()
                self.assertEqual(response.status, 400)
                self.assertEqual(json.load(response), {"error": "Invalid request target"})
            finally:
                response.close()

    def test_invalid_unicode_rejected_without_creating_ticket(self):
        previous = self.request("/api/stats")[1]["total"]
        status, response = self.request("/api/tickets", {
            "title": "Invalid \ud800 ticket", "description": "VPN timeout", "impact": "team"
        })
        self.assertEqual(status, 400)
        self.assertIn("title", response["error"])
        self.assertEqual(self.request("/api/stats")[1]["total"], previous)

    def test_truncated_request_body_does_not_create_ticket(self):
        previous = self.request("/api/stats")[1]["total"]
        body = b'{"title":"Network","description":"VPN failed","impact":"team"}'
        host = f"127.0.0.1:{self.server.server_port}"
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=3) as client:
            headers = (f"POST /api/tickets HTTP/1.0\r\nHost: {host}\r\n"
                       f"Content-Type: application/json\r\nContent-Length: {len(body) + 5}\r\n\r\n")
            client.sendall(headers.encode("ascii") + body)
            client.shutdown(socket.SHUT_WR)
            response = http.client.HTTPResponse(client)
            response.begin()
            try:
                self.assertEqual(response.status, 400)
            finally:
                response.close()
        self.assertEqual(self.request("/api/stats")[1]["total"], previous)

    def test_missing_route(self):
        self.assertEqual(self.request("/api/not-a-route")[0], 404)
        self.assertEqual(self.request("/api/tickets/99999")[0], 404)

    def test_static_assets_and_headers(self):
        for path, content in (("/", b"Ticket operations"), ("/style.css", b":root"), ("/app.js", b"use strict")):
            with urlopen(self.base+path, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(content, resp.read())
                self.assertEqual(resp.headers["X-Content-Type-Options"], "nosniff")


if __name__ == "__main__":
    unittest.main()
