"""Loopback integration tests with the same endpoints the browser uses."""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from agentcrew.backend import LLMBackend
from agentcrew.export import render_tests
from agentcrew.probes import manifest
from agentcrew.server import CrewServer
from agentcrew.tasks import SPECS
from start_agentcrew import open_workbench


class Workbench(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {}, clear=True):
            cls.server = CrewServer(0, model=LLMBackend())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, path, body=None, headers=None):
        client = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        payload = (
            None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        )
        try:
            client.request(
                "GET" if payload is None else "POST",
                path,
                body=payload,
                headers={"Content-Type": "application/json", **(headers or {})},
            )
            response = client.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            client.close()

    def test_matched_endpoint_accepts_only_a_bundled_pair(self):
        headers = {"X-AgentCrew": "verify"}
        for payload in (
            {"pair": False},
            {"pair": 21},
            {"pair": -1},
            {"pair": 0, "draft": "ignore"},
        ):
            self.assertEqual(self.request("/api/matched", payload, headers)[0], 400)
        self.assertEqual(self.request("/api/matched", {"pair": 1})[0], 400)
        with patch.object(LLMBackend, "chat", side_effect=AssertionError("Unexpected model call")):
            status, _, raw = self.request("/api/examples/matched")
            self.assertEqual(status, 200)
            summary = json.loads(raw)
            self.assertEqual(len(summary["pairs"]), 21)
            status, _, raw = self.request("/api/matched", {"pair": 0}, headers)
            self.assertEqual(status, 200)
            result = json.loads(raw)
            self.assertEqual(result["pair"], summary["pairs"][0])
            self.assertEqual(result["diagnosis"], summary["diagnosis"][0])
            self.assertIn("def clean_checkins(", result["draft"])
            self.assertNotIn(result["draft"], result["prompts"]["user"])
            self.assertTrue(result["prompts"]["visible_suffix"].endswith(result["draft"]))
        with patch("agentcrew.matched.verify", side_effect=ValueError("private")):
            status, _, raw = self.request("/api/matched", {"pair": 0}, headers)
            self.assertEqual(status, 409)
            self.assertNotIn(b"private", raw)

    def test_fixed_port_cannot_share_an_existing_workbench(self):
        with self.assertRaises(OSError), CrewServer(self.server.server_port, mode="demo"):
            self.fail("A second listener must not share a running server's port.")

    def test_launcher_opens_its_own_session_when_demo_is_already_running(self):
        def read_flags(port):
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                client.request("GET", "/api/health")
                reply = client.getresponse()
                self.assertEqual(reply.status, 200)
                data = json.loads(reply.read())
                return data["allow_live"], data["show_case"]
            finally:
                client.close()

        with patch.dict(os.environ, {}, clear=True), CrewServer(0, mode="demo") as demo:
            with open_workbench(demo.server_port) as new:
                self.assertNotEqual(demo.server_port, new.server_port)
                threads = []
                try:
                    for server in (demo, new):
                        thread = threading.Thread(
                            target=server.serve_forever, args=(0.05,), daemon=True
                        )
                        thread.start()
                        threads.append((server, thread))
                    for _ in range(5):
                        self.assertEqual(read_flags(demo.server_port), (False, False))
                        self.assertEqual(read_flags(new.server_port), (True, True))
                finally:
                    for server, thread in threads:
                        server.shutdown()
                        thread.join(timeout=3)
                        self.assertFalse(thread.is_alive())

    def test_loopback_only_and_assets(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ("/", "/style.css", "/mark.svg", "/app.js"):
            code, h, body = self.request(path)
            self.assertEqual(code, 200)
            self.assertTrue(body)
            self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"])
            self.assertEqual(h["Cache-Control"], "no-store")
        self.assertEqual(self.request("/private")[0], 404)

    def test_custom_model_requires_explicit_local_configuration(self):
        code, _, body = self.request("/api/rebuild/examples")
        self.assertEqual(code, 200)
        self.assertEqual(set(json.loads(body)), {"recent", "minutes", "path", "dispatch", "ledger"})
        self.assertEqual(self.request("/api/rebuild", {"sample": "minutes"})[0], 400)
        self.assertEqual(
            self.request("/api/rebuild", {"request": {}}, {"X-AgentCrew": "verify"})[0], 400
        )
        self.assertEqual(
            self.request("/api/rebuild", {"request": {}}, {"X-AgentCrew": "local-model"})[0], 403
        )
        self.assertEqual(
            self.request("/api/rebuild", {"sample": "0"}, {"X-AgentCrew": "verify"})[0], 400
        )
        code, _, body = self.request(
            "/api/rebuild", {"sample": "minutes"}, {"X-AgentCrew": "verify"}
        )
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["replayed"])
        self.assertIn("from solution import booked_minutes", json.loads(body)["tests"])

    def test_replication_uses_only_fixed_pairs(self):
        self.assertEqual(self.request("/replication.js")[0], 200)
        code, _, body = self.request("/api/examples/replication")
        self.assertEqual(code, 200)
        self.assertEqual(len(json.loads(body)["pairs"]), 21)
        self.assertEqual(self.request("/api/replication", {"pair": 0})[0], 400)
        for value in (-1, 21, True, 0.0, "0", "invalid", None):
            self.assertEqual(
                self.request("/api/replication", {"pair": value}, {"X-AgentCrew": "verify"})[0], 400
            )
        code, _, body = self.request("/api/replication", {"pair": 0}, {"X-AgentCrew": "verify"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["key"], "clean_checkins")

    def test_health_no_provider_requests_or_secrets(self):
        code, _, body = self.request("/api/health")
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(len(data["tasks"]), 7)
        self.assertFalse(data["live_available"])
        self.assertNotIn("api_key", data)
        self.assertTrue(data["show_case"])

    def test_browser_guardrails_and_rejected_input(self):
        for h in (
            {"Host": "not-local.invalid"},
            {"Origin": "https://not-local.invalid"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertEqual(self.request("/api/run", {"task": "fibonacci"}, h)[0], 403)
        for body in (
            [],
            {},
            b"{",
            b" " * 50000,
            {"task": "unsupported"},
            {"task": 3},
            {"task": "fibonacci", "mode": "live", "draft": "text"},
            {"task": "fibonacci", "strict": 1},
            {"task": "prime", "key": "n/a"},
            {"task": "word count", "mode": "inspect"},
            {"task": "prime", "mode": "other"},
        ):
            with self.subTest(kind=type(body).__name__):
                self.assertEqual(self.request("/api/run", body)[0], 400)
        self.assertEqual(self.request("/api/run", {}, {"Content-Type": "text/plain"})[0], 400)
        self.assertEqual(self.request("/api/recheck", {})[0], 400)

    def test_two_run_limit_and_recovery(self):
        with self.server.permit, self.server.permit:
            self.assertEqual(self.request("/api/run", {"task": "prime"})[0], 429)
        code, _, raw = self.request("/api/run", {"task": "prime", "mode": "demo"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["status"], "passed")

    def test_stream_matches_record(self):
        code, h, raw = self.request("/api/stream", {"task": "clean_checkins", "mode": "demo"})
        self.assertEqual(code, 200)
        self.assertIn("ndjson", h["Content-Type"])
        messages = [json.loads(line) for line in raw.splitlines()]
        record = messages[-1]["result"]
        self.assertEqual([e for e in messages[:-1] if "heartbeat" not in e], record["events"])
        self.assertEqual(record["status"], "passed")
        self.assertEqual(record["calls"], [])

    def test_bad_syntax_is_a_stopped_run(self):
        code, _, raw = self.request(
            "/api/run", {"mode": "inspect", "task": "prime", "draft": "bad syntax"}
        )
        self.assertEqual(code, 200)
        r = json.loads(raw)
        self.assertEqual(r["status"], "error")
        self.assertFalse(r["tests_passed"])

    def test_strict_stop_and_opt_in_fallback(self):
        for strict, mode in [(True, "stopped"), (False, "demo")]:
            _, _, raw = self.request(
                "/api/run", {"task": "fibonacci", "mode": "live", "strict": strict}
            )
            r = json.loads(raw)
            self.assertEqual(r["mode"], mode)
            self.assertEqual(r["fallback_occurred"], not strict)

    def test_recheck_and_validation(self):
        for tag in ("transfer", "control", "live", "study", "ablation"):
            code, _, raw = self.request("/api/examples/" + tag)
            self.assertEqual(code, 200)
            self.assertTrue(json.loads(raw))
        code, _, body = self.request("/api/recheck", b"", {"X-AgentCrew": "verify"})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["reproduced"])
        self.assertEqual(self.request("/api/challenge", {"key": "unknown"})[0], 400)
        self.assertEqual(self.request("/api/export-tests", {"key": "unknown"})[0], 400)


class StandaloneTests(TestCase):
    def test_only_known_module_and_literal_data(self):
        with self.assertRaises(ValueError):
            render_tests("missing", [{}])
        with self.assertRaises(ValueError):
            render_tests("fibonacci", [{"expr": "other(0)", "origin": "test"}])

    def test_portable_suites_execute_with_trusted_fixtures(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for key, spec in SPECS.items():
                checks = manifest(
                    spec, [*spec.tests, *(t.to_test_case() for t in spec.edge_findings)]
                )
                (folder / (key + ".py")).write_text(spec.final_code, encoding="utf-8")
                name = "test_" + key + ".py"
                (folder / name).write_text(render_tests(key, checks), encoding="ascii")
                output = subprocess.run(
                    [sys.executable, "-B", "-S", name],
                    cwd=folder,
                    capture_output=True,
                    timeout=12,
                    check=False,
                )
                self.assertEqual(output.returncode, 0, output.stderr)
                self.assertIn(
                    f"Ran {len(checks) + len(spec.validation)} tests".encode(), output.stderr
                )
