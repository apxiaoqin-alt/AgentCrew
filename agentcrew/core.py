"""A small coding crew with real handoffs, observable provenance and frozen suites."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, replace
from queue import Empty, Queue

from .backend import (
    CODE_RULES,
    LLMBackend,
    case_schema,
    code_request,
    input_domain,
    patch_request,
    plan_request,
    probes_request,
    safe_reason,
)
from .evidence import (
    EventBus,
    RunResult,
    attribute,
    diff,
    digest,
    failure_report,
    repair_hints,
    report,
    review_code,
)
from .probes import (
    clean_text,
    decode_probe,
    expected,
    manifest,
    parse_model_cases,
    unbox,
    validate_schema,
)
from .runner import RunnerError, run_suite, run_tests
from .subset import Unsupported, check_tree
from .tasks import EdgeFinding, TaskSpec, TestCase, mock_spec_for, resolve

__all__ = [
    "AgentCrew",
    "LLMBackend",
    "mock_spec_for",
    "review_code",
    "run_tests",
    "EdgeFinding",
    "TaskSpec",
    "TestCase",
    "RunResult",
    "EventBus",
]
MAX_FIX_ROUNDS = 2
ROLES = {
    "Planner": "planner",
    "Coder-A": "coder",
    "Coder-B": "coder",
    "Reviewer": "reviewer",
    "Tester": "tester",
    "Merger": "merger",
    "Solo": "solo",
}


class StopRun(Exception):
    pass


def _parse_code(value):
    code = unbox(value)
    if len(code) >= 8000:
        raise ValueError("Code response too long")
    return code + "\n"


class _Session:
    """All mutable run state is private to one request, including its model budget."""

    def __init__(self, config, task, bus, draft):
        self.cfg = config
        self.structured = bool(getattr(config.llm, "structured", False))
        self.spec = s = resolve(task)
        self.bus = bus
        self.is_solo = config.solo
        self.local_draft = draft
        self.guard = threading.Lock()
        self.deadline = time.monotonic() + config.budget
        self.stages = {}
        self.unavailable = False
        requested = (
            "inspect"
            if draft is not None
            else config.mode or ("live" if config.llm.enabled else "demo")
        )
        if self.is_solo and (requested != "live" or draft is not None):
            raise ValueError("Solo comparison requires Live and a model.")
        self.use_model = requested == "live"
        self.track = (
            "solo"
            if self.is_solo
            else "inspect"
            if draft is not None
            else "crew"
            if config.enable_coder_b
            else "ablation"
        )
        self.r = RunResult(
            task,
            s.function_name,
            s.title,
            s.signature,
            s.description,
            requested_mode=requested,
            track=self.track,
            coder_b_enabled=config.enable_coder_b and not self.is_solo,
        )
        self.r.sources = self.stages

    def emit(self, who, kind, message, detail="", state="", source=""):
        self.bus.emit(who, ROLES[who], kind, message, detail, state=state, source=source)

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise StopRun("Overall time budget exceeded. No incomplete result was accepted.")
        return left

    def note_fallback(self, who, stage, reason):
        msg = f"{stage} — {reason}"
        with self.guard:
            self.r.fallback_reasons.append(msg)
            self.r.fallback_occurred = True
        self.emit(who, "fallback", "FALLBACK · " + msg, source="fixture")

    def _request(self, who, stage, prompt, diagnosis):
        # Bound wall time even if a provider trickles out response bytes.
        budget = min(self.cfg.call_timeout, self.remaining())
        q = Queue(maxsize=1)
        client = self.cfg.llm
        start_ms = self.bus.now()

        def ask():
            try:
                options = {}
                if getattr(client, "structured", False) and stage in (
                    "baseline",
                    "edges",
                    "self_tests",
                    "second_look",
                ):
                    options["schema"] = case_schema(self.spec, stage == "edges")
                text = client.chat(*prompt, timeout=budget, **options)
                if "schema" in options:
                    validate_schema(text, options["schema"])
                usage = client.usage() if hasattr(client, "usage") else {}
                q.put((text, usage, None))
            except Exception as exc:
                q.put(("", {}, exc))

        threading.Thread(target=ask, daemon=True, name=f"model-{stage}").start()
        try:
            text, usage, error = q.get(timeout=budget)
        except Empty:
            text, usage, error = "", {}, TimeoutError()
        record = dict(
            agent=who,
            stage=stage,
            start_ms=start_ms,
            end_ms=self.bus.now(),
            response=error is None,
            prompt_sha256=digest(prompt[0] + "\n" + prompt[1]),
        )
        if stage.startswith("repair_"):
            record["diagnosis_in_prompt"] = diagnosis
        if isinstance(usage, dict):
            for key in ("prompt_tokens", "completion_tokens"):
                if type(usage.get(key)) is int and usage[key] >= 0:
                    record[key] = usage[key]
        with self.guard:
            self.r.calls.append(record)
        if error is not None:
            raise error
        return text

    def generate(self, who, stage, prompt, parse, fixture, *, diagnosis=False):
        with self.guard:
            circuit_open = self.unavailable
        if self.use_model and not circuit_open:
            try:
                value = parse(self._request(who, stage, prompt, diagnosis))
            except StopRun:
                raise
            except Exception as exc:
                reason = safe_reason(exc)
                if self.cfg.strict or self.is_solo:
                    raise StopRun(
                        f"{stage} stopped: {reason}. Strict Live forbids fallback."
                    ) from exc
                if isinstance(exc, (OSError, RuntimeError)):
                    with self.guard:
                        self.unavailable = True
                self.note_fallback(who, stage, reason)
            else:
                with self.guard:
                    self.stages[stage] = "model"
                return value
        elif self.use_model:
            self.note_fallback(who, stage, "model unavailable earlier in this run")
        with self.guard:
            self.stages[stage] = "fixture"
        return fixture

    def begin(self):
        who = "Solo" if self.is_solo else "Planner"
        if self.use_model:
            if not self.cfg.llm.enabled:
                if self.cfg.strict or self.is_solo:
                    raise StopRun("No model configured. Strict Live requires a model.")
                self.note_fallback(who, "whole run", "no model configured")
                self.use_model = False
            else:
                model = self.cfg.llm.model
                self.r.model = (
                    model if re.fullmatch(r"[-\w.:/+]{1,110}", model) else "configured model"
                )
                try:
                    self.r.endpoint = self.cfg.llm.endpoint
                except (AttributeError, ValueError):
                    self.r.endpoint = "configured host"
                self.emit(who, "info", f"Live requested · {self.r.model} · {self.r.endpoint}")
        if not self.use_model:
            msg = (
                "Local draft · offline review, no model or automatic replacement"
                if self.local_draft is not None
                else "DEMO MODE (simulated) · prewritten code, executed checks"
            )
            self.emit(who, "info", msg)

    def build(self):
        s = self.spec
        if self.is_solo:
            return self.build_solo()
        self.emit("Planner", "plan", f"Freeze {s.signature}", s.description, "running")
        plan = self.generate(
            "Planner",
            "plan",
            plan_request(s),
            lambda t: clean_text(t, 1600),
            f"A: implement {s.signature}. B: probe the boundaries of this contract. "
            "Tester: run normal and independent checks together.",
        )
        self.emit(
            "Planner", "plan", "Contract shared with both coders", plan, "done", self.stages["plan"]
        )
        start = threading.Barrier(2, timeout=6)

        def coder_a():
            self.emit("Coder-A", "code", "Prepare the first revision", state="running")
            start.wait()
            if self.local_draft is not None:
                code = self.local_draft
                with self.guard:
                    self.stages["draft"] = "user"
            else:
                code = self.generate(
                    "Coder-A", "draft", code_request(s, plan), _parse_code, s.draft_code
                )
            self.emit(
                "Coder-A",
                "code",
                f"Draft ready · {s.function_name}",
                code,
                "done",
                self.stages["draft"],
            )
            return code

        def coder_b():
            if self.r.coder_b_enabled:
                self.emit("Coder-B", "code", "Find independent edge cases", state="running")
            start.wait()
            if not self.r.coder_b_enabled:
                self.emit("Coder-B", "info", "Disabled for ablation", state="skipped")
                return []
            edges = self.generate(
                "Coder-B",
                "edges",
                probes_request(s, plan, edge=True, structured=self.structured),
                lambda t: parse_model_cases(t, s, True),
                list(s.edge_findings),
            )
            self.emit(
                "Coder-B",
                "code",
                f"{len(edges)} proposed edge cases",
                "\n".join(f"{e.id} · {e.text}  {e.expr}" for e in edges),
                "done",
                self.stages["edges"],
            )
            return edges

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="coder") as pool:
            jobs = {pool.submit(coder_a): "Coder-A", pool.submit(coder_b): "Coder-B"}
            outputs, failures = {}, {}
            # A failing sibling must not hide an independent failure. Both requests
            # already share one wall-clock budget. Emit each cause as it arrives.
            for job in as_completed(jobs):
                who = jobs[job]
                try:
                    outputs[who] = job.result()
                except (StopRun, threading.BrokenBarrierError) as exc:
                    reason = str(exc) or "Parallel start failed"
                    failures[who] = reason
                    self.emit(who, "error", reason, state="failed")
            if failures:
                raise StopRun(" | ".join(f"{k}: {failures[k]}" for k in sorted(failures)))
            code, edges = outputs["Coder-A"], outputs["Coder-B"]
        self.r.coder_b_findings = [asdict(f) for f in edges]
        self.emit("Reviewer", "review", "Check the signature and each probe", state="running")
        notes = review_code(code)
        checks = []
        for f in edges:
            arg, idx = decode_probe(s, f.expr)
            ans, error = expected(s, arg, idx)
            if error != f.raises or ans != f.expected_repr:
                raise StopRun("A probe contradicted its contract. Review the test before running.")
            checks.append(f"{f.id} → {f.expr} checked against {s.function_name}")
        self.check_program(code, self.stages["draft"])
        self.stages["review"] = "static"
        self.emit(
            "Reviewer",
            "review",
            f"Signature checked · {len(edges)} verified probes",
            "\n".join(notes + checks),
            "done",
            "static",
        )
        self.emit("Tester", "test", "Build the baseline and freeze the suite", state="running")
        baseline = self.generate(
            "Tester",
            "baseline",
            probes_request(s, plan, edge=False, structured=self.structured),
            lambda t: parse_model_cases(t, s, False),
            list(s.tests),
        )
        return code, baseline + [f.to_test_case() for f in edges]

    def build_solo(self):
        """One programmer sees their own code and previous choices on every turn."""
        s = self.spec
        self.emit("Solo", "plan", "Solo programmer · self-review allowed", state="running")
        contract = f"Contract for {s.signature}\n{s.description}"
        role = "You are one solo Python programmer. "
        plan = self.generate(
            "Solo",
            "plan",
            (role + "Plan a robust solution in 60 words. Consider edge cases.", contract),
            lambda t: clean_text(t, 1600),
            None,
        )
        context = contract + "\nYour plan\n" + plan
        code = self.generate("Solo", "draft", (role + CODE_RULES, context), _parse_code, None)
        self.check_program(code, "model")
        self.emit("Solo", "code", "Draft ready for self-review", code, "running", "model")
        context += "\nYour code\n" + code
        cases = []
        for stage in ("self_tests", "second_look"):
            instruction = (
                role + "Review your own implementation. Pick 3 distinct inputs "
                "likely to uncover bugs. Include edge cases. Use fresh inputs "
                'different from any earlier ones. Use {"input":VALUE} for each item. '
                'Return {"cases":[...]} and no other text. Replace VALUE with '
                + input_domain(s, structured=self.structured)
                + ". Use tiny examples. No additional fields or expected outputs."
            )
            extra = self.generate(
                "Solo",
                stage,
                (instruction, context),
                lambda t: parse_model_cases(t, s, False),
                None,
            )
            context += "\nYour checks\n" + "\n".join(t.expr for t in extra)
            cases.extend(replace(t, origin="solo") for t in extra)
        self.emit(
            "Solo", "test", f"Selected {len(cases)} self-checks", state="done", source="model"
        )
        return code, cases

    def check_program(self, code, source):
        if source != "fixture":
            check_tree(code, self.spec.function_name)

    def execute(self, code, tests, source):
        return run_suite(
            code, self.spec, tests, native=source == "fixture", timeout=min(6, self.remaining())
        )

    def pipeline(self):
        self.begin()
        r, s = self.r, self.spec
        code, cases = self.build()
        tests = r.generated_tests = manifest(s, cases)
        r.sources["execution"] = "local"
        trace = "\n".join(f"{t['name']} [{t['origin']}] {t['source_finding']}" for t in tests)
        distinct = len({t["expr"] for t in tests})
        note = f" · {distinct} unique expressions" if distinct < len(tests) else ""
        self.emit("Tester", "test", f"{len(tests)} checks ready{note}", trace, "running", "local")
        source = self.stages["draft"]
        while True:
            suite = self.execute(code, tests, source)
            version = dict(
                code=code,
                sha256=digest(code),
                source=source,
                suite=suite,
                review=review_code(code),
                diff=diff(r.versions[0]["code"], code) if r.versions else "",
            )
            r.versions.append(version)
            r.final_code, r.test_output = code, suite["output"]
            r.fix_rounds = len(r.versions) - 1
            message = f"v{len(r.versions)} · {suite['passed']}/{suite['count']} passed"
            self.emit(
                "Tester",
                "test",
                message,
                suite["output"],
                "done" if suite["ok"] else "failed",
                "local",
            )
            if suite["ok"] or self.local_draft is not None:
                break
            if r.fix_rounds >= self.cfg.max_fix_rounds:
                self.emit("Tester", "test", "Fix-loop retry limit reached", state="failed")
                break
            feedback = failure_report(suite["rows"])
            diagnosis = False
            self.emit("Tester", "test", "Return only failing probes to the author", feedback)
            if not self.is_solo and self.cfg.include_diagnosis:
                hints = repair_hints(code)
                if hints:
                    diagnosis = True
                    advice = "\n".join(hints)
                    self.emit(
                        "Reviewer",
                        "review",
                        "Send a static diagnosis to Coder-A",
                        advice,
                        "done",
                        "static",
                    )
                    feedback += "\nReviewer diagnosis to check against the failure:\n" + advice
            if len(r.versions) > 1 and code.strip() == r.versions[-2]["code"].strip():
                feedback += "\nThe last patch returned unchanged code. Rewrite the failing logic."
            author = "Solo" if self.is_solo else "Coder-A"
            self.emit(author, "fix", "Revise the implementation", state="running")
            stage = f"repair_{r.fix_rounds + 1}"
            code = self.generate(
                author,
                stage,
                patch_request(s, code, feedback, self.is_solo),
                _parse_code,
                s.final_code,
                diagnosis=diagnosis,
            )
            source = self.stages[stage]
            self.emit(author, "fix", f"Candidate v{len(r.versions) + 1}", code, "done", source)
            self.check_program(code, source)
            if not self.is_solo:
                self.emit(
                    "Reviewer",
                    "review",
                    "Review candidate against the same signature",
                    "\n".join(review_code(code)),
                    "done",
                    "static",
                )
            self.emit("Tester", "test", "Rerun every frozen check", state="running")
        attribute(r)
        self.emit("Merger", "merge", "Freeze both versions for independent checks", state="running")
        validation = manifest(s, [replace(t, origin="validation") for t in s.validation])
        for label, v in (("draft", r.versions[0]), ("final", r.versions[-1])):
            r.validation[label] = self.execute(v["code"], validation, v["source"])
        r.tests_passed = suite["ok"]
        r.status = (
            "failed" if not suite["ok"] else "passed" if r.validation["final"]["ok"] else "missed"
        )
        r.sources["validation"] = "local"
        self.emit(
            "Merger",
            "merge",
            {
                "passed": "All suites passed",
                "failed": "Unresolved checks",
                "missed": "Suite passed, external checks found a miss",
            }[r.status],
            r.validation["final"]["output"],
            "done" if r.status == "passed" else "failed",
            "local",
        )

    def run(self):
        r = self.r
        try:
            self.pipeline()
        except (
            StopRun,
            RunnerError,
            Unsupported,
            ValueError,
            SyntaxError,
            threading.BrokenBarrierError,
        ) as exc:
            r.status = "error"
            r.error = str(exc)[:300] or "Parallel start failed"
            self.emit("Merger", "error", r.error, state="failed")
        used = set(self.stages.values())
        if self.local_draft is not None:
            r.mode, r.backend = "inspect", "local"
        elif r.status == "error" and self.use_model:
            r.mode, r.backend = "stopped", "incomplete"
        elif r.track == "transfer":
            r.mode, r.backend = "transfer", "recorded+llm"
        elif "model" in used:
            r.mode, r.backend = ("mixed", "mixed") if "fixture" in used else ("live", "llm")
        else:
            r.mode, r.backend = "demo", "mock"
        r.elapsed_ms = self.bus.now()
        r.events = self.bus.events
        r.report_markdown = report(r)
        return r


class AgentCrew:
    def __init__(
        self,
        llm=None,
        pace=0.0,
        mode=None,
        enable_coder_b=True,
        max_fix_rounds=2,
        *,
        strict=False,
        solo=False,
        budget=240,
        call_timeout=90,
        include_diagnosis=True,
    ):
        if mode not in (None, "demo", "live"):
            raise ValueError("Mode must be demo, live or automatic")
        if not 0 <= max_fix_rounds <= MAX_FIX_ROUNDS or budget <= 0 or call_timeout <= 0:
            raise ValueError("Invalid execution budget")
        self.llm = llm or LLMBackend()
        if strict and mode == "demo":
            raise ValueError("Strict Live cannot use Demo.")
        self.mode, self.enable_coder_b = "live" if strict else mode, enable_coder_b
        self.max_fix_rounds, self.strict, self.solo = max_fix_rounds, strict, solo
        self.budget, self.call_timeout = budget, call_timeout
        self.include_diagnosis = include_diagnosis

    def run(self, task, *, sink=None, draft=None):
        if type(task) is not str or not task.strip() or len(task) > 500:
            raise ValueError("Choose a task of up to 500 characters.")
        if draft is not None and (type(draft) is not str or not 0 < len(draft) <= 8000):
            raise ValueError("Provide a draft of 1 to 8,000 characters.")
        if draft is not None:
            draft.encode("utf-8")
        return _Session(self, task, EventBus(sink), draft).run()
