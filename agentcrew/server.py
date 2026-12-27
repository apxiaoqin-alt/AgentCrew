"""Small loopback workbench. No arbitrary paths, network configuration or keys in requests."""

from __future__ import annotations

import json
import queue
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .backend import LLMBackend
from .challenge import challenge
from .core import AgentCrew
from .export import render_patch_tests, render_tests
from .patchlab import compare_pair
from .replay import verify_record
from .runner import RunnerError
from .study import read_example
from .tasks import catalog, resolve

WEB = Path(__file__).with_name("web")
FILES = {
    "/": ("index.html", "text/html"),
    "/index.html": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/editors.js": ("editors.js", "text/javascript"),
    "/patchlab.js": ("patchlab.js", "text/javascript"),
    "/replication.js": ("replication.js", "text/javascript"),
    "/rebuild.js": ("rebuild.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
MAX_REQUEST = 49152


class CrewServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, address reuse can bind two running workbenches to one
    # endpoint. The browser might then open an earlier session or mode.
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, port, mode=None, strict=False, model=None):
        self.default_mode = mode or "demo"  # opening a tab never makes a model call
        self.show_case = (
            mode is None and (WEB.parent.parent / "examples" / "transfer.json").is_file()
        )
        self.allow_live = mode != "demo"
        self.strict = strict
        self.model = model or LLMBackend()
        self.permit = threading.BoundedSemaphore(2)
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentCrew"
    timeout = 10

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def _local(self):
        allowed = [f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")]
        host = self.headers.get("Host", "")
        return (
            len(self.headers.get_all("Host", [])) == 1
            and len(self.headers.get_all("Origin", [])) <= 1
            and host in allowed
            and self.headers.get("Origin", "http://" + host) == "http://" + host
            and self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none")
        )

    def headers_for(self, status, ctype, length=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'none'; base-uri 'none'",
        )
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def send_data(self, code, body, ctype):
        self.headers_for(code, ctype, len(body))
        self.wfile.write(body)

    def respond(self, code, value):
        self.send_data(code, json.dumps(value, allow_nan=False).encode(), "application/json")

    def do_GET(self):
        if not self._local():
            return self.respond(403, {"error": "Open the loopback address shown by AgentCrew."})
        if self.path in FILES:
            name, ctype = FILES[self.path]
            return self.send_data(200, (WEB / name).read_bytes(), ctype)
        if self.path == "/api/health":
            return self.respond(
                200,
                dict(
                    status="ok",
                    service="agentcrew",
                    default_mode=self.server.default_mode,
                    show_case=self.server.show_case,
                    allow_live=self.server.allow_live,
                    strict=self.server.strict,
                    live_available=self.server.model.enabled,
                    local_model=getattr(self.server.model, "local", False),
                    local_rebuild=bool(
                        self.server.allow_live
                        and getattr(self.server.model, "local", False)
                        and getattr(self.server.model, "structured", False)
                    ),
                    tasks=catalog(),
                ),
            )
        if self.path == "/api/rebuild/examples":
            from .rebuild import SAMPLES, sample

            try:
                briefs = {label: sample(label)["request"] for label in SAMPLES}
            except (OSError, ValueError, TypeError, KeyError):
                return self.respond(409, {"error": "Saved briefs are unavailable."})
            return self.respond(200, briefs)
        if self.path in (
            "/api/examples/live",
            "/api/examples/first-pass",
            "/api/examples/study",
            "/api/examples/ablation",
            "/api/examples/transfer",
            "/api/examples/control",
            "/api/examples/crossover",
            "/api/examples/replication",
            "/api/examples/two-way",
            "/api/examples/matched",
        ):
            try:
                example = read_example(self.path.rsplit("/", 1)[1])
            except (KeyError, ValueError):
                return self.respond(
                    409,
                    {"error": "Saved record missing or changed. Restore the original examples."},
                )
            return self.respond(200, example)
        self.respond(404, {"error": "Unknown address."})

    def read_body(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Expected JSON with a content length.")
        if not self.body:
            raise ValueError("A JSON request is required.")

        def unique(pairs):
            if len(dict(pairs)) != len(pairs):
                raise ValueError("Duplicate JSON property.")
            return dict(pairs)

        try:
            data = json.loads(self.body.decode("utf-8"), object_pairs_hook=unique)
        except (ValueError, RecursionError):
            raise ValueError("Bad JSON.") from None
        return data

    def parse_run(self):
        data = self.read_body()
        if type(data) is not dict or set(data) - {"task", "mode", "strict", "with_b", "draft"}:
            raise ValueError("Unknown request fields.")
        task = data.get("task")
        if type(task) is not str or not 0 < len(task) <= 500 or not task.isprintable():
            raise ValueError("Select a valid contract.")
        resolve(task)
        mode = data.get("mode", "demo")
        if mode not in ("demo", "live", "inspect"):
            raise ValueError("Choose Demo, Live or Inspect.")
        if mode == "live" and not self.server.allow_live:
            raise ValueError("This server has disabled Live.")
        if (
            type(data.get("strict", False)) is not bool
            or type(data.get("with_b", True)) is not bool
        ):
            raise ValueError("Invalid run options.")
        if mode == "inspect":
            code = data.get("draft")
            if type(code) is not str or not 0 < len(code) <= 8000:
                raise ValueError("Supply a single function under 8,000 characters.")
            try:
                code.encode("utf-8")
            except UnicodeError:
                raise ValueError("Invalid Unicode in function.") from None
        elif "draft" in data:
            raise ValueError("Drafts stay local. Use Inspect.")
        return data

    def rebuild(self):
        from . import rebuild
        from .subset import Unsupported

        try:
            data = self.read_body()
            if type(data) is not dict:
                raise ValueError
            action = self.headers.get("X-AgentCrew")
            fresh = action == "local-model" and set(data) == {"request"}
            editing = action == "check-edit"
            if fresh:
                if not self.server.allow_live or not getattr(self.server.model, "local", False):
                    return self.respond(403, {"error": "A configured local model is required."})
            elif not editing and (
                action != "verify"
                or set(data) != {"sample"}
                or data["sample"] not in rebuild.SAMPLES
            ):
                raise ValueError
        except ValueError:
            return self.respond(
                400, {"error": "Select a recorded brief or request local generation."}
            )
        if not self.server.permit.acquire(blocking=False):
            return self.respond(429, {"error": "Two runs are already in progress."})
        try:
            if editing:
                return self.respond(200, rebuild.try_edit(data))
            result = (
                rebuild.generate(data["request"], self.server.model)
                if fresh
                else rebuild.verify(rebuild.sample(data["sample"]))
            )
            # Serialize the original values here so downloaded reports preserve numeric types.
            output = dict(
                record=result,
                replayed=not fresh,
                json=json.dumps(result, indent=2, allow_nan=False),
                tests=rebuild.tests(result),
                handoff=rebuild.handoff(result),
                followup=None if fresh else rebuild.followup(data["sample"]),
            )
        except (RunnerError, Unsupported, ValueError) as exc:
            return self.respond(
                400 if fresh or editing else 409, {"error": "Stopped. " + str(exc)[:220]}
            )
        except Exception:
            return self.respond(409, {"error": "Unable to complete the comparison. No fallback."})
        finally:
            self.server.permit.release()
        return self.respond(200, output)

    def do_POST(self):
        # Read the bounded body once before replying. Closing with unread request data can
        # reset a Windows connection before the client receives a 400/403/429 response.
        lengths = self.headers.get_all("Content-Length", [])
        if (
            len(lengths) != 1
            or not lengths[0].isascii()
            or not lengths[0].isdecimal()
            or len(lengths[0]) > 8
            or self.headers.get("Transfer-Encoding")
        ):
            return self.respond(400, {"error": "Expected one JSON request with a content length."})
        size = int(lengths[0])
        limit = MAX_REQUEST
        if self.path == "/api/rebuild" and self.headers.get("X-AgentCrew") == "check-edit":
            limit = 131072  # two functions plus a bounded list of input arguments
        try:
            self.body = self.rfile.read(min(size, max(65536, limit)))
        except (OSError, TimeoutError):
            return
        if size > limit or len(self.body) != size:
            return self.respond(400, {"error": "Invalid request size."})
        if not self._local():
            return self.respond(403, {"error": "Local requests only."})
        if self.path == "/api/rebuild":
            return self.rebuild()
        if self.path == "/api/export-tests":
            try:
                data = self.read_body()
                self.respond(200, {"text": render_tests(data["key"], data["cases"])})
            except (KeyError, SyntaxError, ValueError, TypeError, RecursionError):
                self.respond(400, {"error": "Check the contract and test data."})
            return
        if self.path == "/api/patch":
            if not self.server.permit.acquire(blocking=False):
                return self.respond(429, {"error": "Two runs are already in progress."})
            try:
                result = compare_pair(self.read_body())
                self.respond(
                    200,
                    {
                        "result": result,
                        "tests": render_patch_tests(result),
                        "json": json.dumps(result, indent=2, allow_nan=False),
                    },
                )
            except (RunnerError, ValueError) as exc:
                self.respond(400, {"error": str(exc)[:220]})
            except (SyntaxError, TypeError, RecursionError, KeyError):
                self.respond(400, {"error": "Check the two functions and example inputs."})
            finally:
                self.server.permit.release()
            return
        if self.path in ("/api/replication", "/api/matched"):
            try:
                data = self.read_body()
                if (
                    not isinstance(data, dict)
                    or set(data) != {"pair"}
                    or self.headers.get("X-AgentCrew") != "verify"
                ):
                    raise ValueError("Expected a pair index.")
                from .replication import SEEDS, TASKS, recheck_pair

                if type(data["pair"]) is not int or not 0 <= data["pair"] < len(SEEDS) * len(TASKS):
                    raise ValueError("Invalid comparison.")
            except ValueError:
                return self.respond(400, {"error": "Expected a valid saved pair index."})
            if not self.server.permit.acquire(blocking=False):
                return self.respond(429, {"error": "Two runs are already in progress."})
            try:
                folder = WEB.parent.parent / "examples" / "replication"
                if self.path == "/api/matched":
                    from .matched import verify

                    result = verify(data["pair"])
                else:
                    result = recheck_pair(folder, data["pair"], bundled=True)
            except Exception:
                return self.respond(409, {"error": "The saved pair could not be reproduced."})
            finally:
                self.server.permit.release()
            return self.respond(200, result)
        if self.path == "/api/challenge":
            if not self.server.permit.acquire(blocking=False):
                return self.respond(429, {"error": "Two runs are already in progress."})
            try:
                self.respond(200, challenge(self.read_body()))
            except (SyntaxError, ValueError, RunnerError, TypeError, RecursionError):
                self.respond(400, {"error": "Check the input domain and function signature."})
            finally:
                self.server.permit.release()
            return
        if self.path not in (
            "/api/run",
            "/api/stream",
            "/api/recheck",
            "/api/first-pass",
            "/api/transfer",
            "/api/crossover",
        ):
            return self.respond(404, {"error": "Unknown address."})
        if self.path in ("/api/recheck", "/api/first-pass", "/api/transfer", "/api/crossover"):
            if self.body or self.headers.get("X-AgentCrew") != "verify":
                return self.respond(400, {"error": "Expected local recheck."})
            if not self.server.permit.acquire(blocking=False):
                return self.respond(429, {"error": "Two runs are already in progress."})
            try:
                if self.path == "/api/crossover":
                    from .crossover import crossover

                    if crossover() != read_example("crossover"):
                        raise ValueError("Mismatched crossover results.")
                    self.respond(200, {"reproduced": True})
                elif self.path == "/api/transfer":
                    from .transfer import verify_case

                    self.respond(200, verify_case())
                else:
                    label = "first-pass" if self.path == "/api/first-pass" else "live"
                    self.respond(200, verify_record(read_example(label)))
            except Exception:
                self.respond(409, {"error": "The saved checks could not be reproduced."})
            finally:
                self.server.permit.release()
            return
        try:
            data = self.parse_run()
        except ValueError as exc:
            return self.respond(400, {"error": str(exc)})
        if not self.server.permit.acquire(blocking=False):
            return self.respond(429, {"error": "Two runs are already in progress."})
        out = queue.Queue()
        stream = self.path == "/api/stream"

        def compute():
            try:
                live = data.get("mode") == "live"
                crew = AgentCrew(
                    mode="live" if live else "demo",
                    llm=self.server.model,
                    strict=live and (self.server.strict or data.get("strict", False)),
                    enable_coder_b=data.get("with_b", True),
                )
                result = crew.run(
                    data["task"], draft=data.get("draft"), sink=out if stream else None
                )
                out.put({"result": result.to_dict()})
            except Exception:
                out.put({"error": "Run halted. Check the contract and try again."})
            finally:
                self.server.permit.release()

        threading.Thread(target=compute, daemon=True).start()
        try:
            if not stream:
                message = out.get(timeout=255)
                if "error" in message:
                    return self.respond(500, message)
                return self.respond(200, message["result"])
            self.headers_for(200, "application/x-ndjson")
            while True:
                try:
                    event = out.get(timeout=6)
                except queue.Empty:
                    event = {"heartbeat": True}
                self.wfile.write(json.dumps(event, allow_nan=False).encode() + b"\n")
                self.wfile.flush()
                if "result" in event or "error" in event:
                    break
        except (ConnectionError, TimeoutError):
            # A disconnect must not release the concurrency permit early.
            return
        except queue.Empty:
            return self.respond(504, {"error": "Time budget exhausted."})


def serve(port=8765, mode=None, strict=False):
    try:
        httpd = CrewServer(port, mode, strict)
    except OSError as exc:
        raise OSError(
            f"Cannot bind to 127.0.0.1:{port}. Try --port {port + 1 if port < 65535 else 8765}"
        ) from exc
    with httpd:
        print(f"AgentCrew at http://127.0.0.1:{httpd.server_port}/  (Ctrl+C to stop)", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
