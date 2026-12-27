"""Run-local trace, review notes, attribution and portable Markdown."""

from __future__ import annotations

import ast
import difflib
import hashlib
import threading
import time
from dataclasses import asdict, dataclass, field


@dataclass
class Event:
    seq: int
    agent: str
    role: str
    kind: str
    message: str
    detail: str = ""
    elapsed_ms: int = 0
    state: str = ""
    source: str = ""


class EventBus:
    def __init__(self, sink=None):
        self._lock = threading.Lock()
        self._events = []
        self._start = time.monotonic()
        self._sink = sink

    def now(self):
        return int((time.monotonic() - self._start) * 1000)

    def emit(self, agent, role, kind, message, detail="", *, state="", source=""):
        with self._lock:
            item = Event(
                len(self._events) + 1, agent, role, kind, message, detail, self.now(), state, source
            )
            self._events.append(item)
            if self._sink is not None:
                self._sink.put(asdict(item))  # local queue only; no I/O under lock
            return item

    @property
    def events(self):
        with self._lock:
            return list(self._events)


@dataclass
class RunResult:
    task: str
    key: str
    spec_title: str
    signature: str
    contract: str
    mode: str = "demo"
    requested_mode: str = "demo"
    backend: str = "mock"
    track: str = "crew"
    model: str = ""
    endpoint: str = ""
    status: str = "running"
    error: str = ""
    elapsed_ms: int = 0
    fallback_occurred: bool = False
    fallback_reasons: list[str] = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    calls: list = field(default_factory=list)
    coder_b_enabled: bool = True
    coder_b_findings: list = field(default_factory=list)
    generated_tests: list = field(default_factory=list)
    events: list = field(default_factory=list)
    versions: list = field(default_factory=list)
    contributions: list = field(default_factory=list)
    validation: dict = field(default_factory=dict)
    comparison: dict = field(default_factory=dict)
    final_code: str = ""
    test_output: str = ""
    tests_passed: bool = False
    fix_rounds: int = 0
    report_markdown: str = ""

    def to_dict(self):
        return asdict(self)


def digest(code):
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def diff(first, last):
    return "\n".join(
        difflib.unified_diff(
            first.splitlines(),
            last.splitlines(),
            fromfile="draft.py",
            tofile="candidate.py",
            lineterm="",
            n=40,
        )
    )


def repair_hints(code):
    """Find a membership test and a set insertion using inconsistent key expressions.

    This is a syntactic hint, not a correctness oracle. The contract and the failing
    probe still determine whether a change is accepted. No task names or values.
    """
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return []
    inserts, queries = [], []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add"
            and isinstance(node.func.value, ast.Name)
            and len(node.args) == 1
        ):
            inserts.append((node.func.value.id, node.args[0]))
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and isinstance(node.ops[0], (ast.In, ast.NotIn))
            and isinstance(node.comparators[0], ast.Name)
        ):
            queries.append((node.comparators[0].id, node.left))
    hints = []
    for table, stored in inserts:
        for owner, lookup in queries:
            if (
                table != owner
                or ast.dump(stored) == ast.dump(lookup)
                or not isinstance(lookup, ast.Name)
            ):
                continue
            if any(isinstance(n, ast.Name) and n.id == lookup.id for n in ast.walk(stored)):
                key = ast.get_source_segment(code, stored)
                hints.append(
                    f"Line {lookup.lineno} looks up {lookup.id} in {table}, "
                    f"but line {stored.lineno} stores {key[:100]}. "
                    f"Use the same key expression {key[:100]} on both lines."
                )
                if len(hints) == 3:
                    return hints
    return hints


def review_code(code):
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return ["Invalid Python syntax"]
    notes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            if not ast.get_docstring(node):
                notes.append(f"{node.name} has no docstring")
            if not node.returns:
                notes.append(f"{node.name} has no return type annotation")
            if any(not a.annotation for a in node.args.args):
                notes.append(f"{node.name} parameters lack type annotations")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("exec", "eval"):
                notes.append(f"Disallowed call to {node.func.id}()")
    notes.extend(repair_hints(code))
    return notes or ["no issues found by the selected style rules"]


def expectation(t):
    return ("raises " + t["raises"]) if t["raises"] else t["expected_repr"]


def failure_report(rows):
    return "\n".join(
        f"{t['name']} [{t['origin']}] {t['expr']} "
        f"expected {expectation(t)}, observed {t['actual']}"
        + (f" | {t['source_finding']}" if t["source_finding"] else "")
        for t in rows
        if t["status"] == "fail"
    )


def attribute(r):
    first = r.versions[0]["suite"]["rows"]
    last = {t["name"]: t for t in r.versions[-1]["suite"]["rows"]}
    base = [t for t in first if not t["origin"].startswith("coder-b:")]
    base_inputs = {(repr(t["arg"]), t["index"]) for t in base}
    r.comparison = {
        "baseline_total": len(base),
        "baseline_passed": sum(t["status"] == "pass" for t in base),
        "total": len(first),
        "passed": r.versions[0]["suite"]["passed"],
        "draft_sha256": r.versions[0]["sha256"],
    }
    for t in first:
        if not t["origin"].startswith("coder-b:"):
            continue
        end = last[t["name"]]["status"]
        r.contributions.append(
            dict(
                name=t["name"],
                origin=t["origin"],
                finding=t["source_finding"],
                unique=(repr(t["arg"]), t["index"]) not in base_inputs,
                before=t["status"],
                after=end,
                resolved=t["status"] == "fail" and end == "pass",
            )
        )
    r.comparison["extra_failures"] = sum(
        t["unique"] and t["before"] == "fail" for t in r.contributions
    )


def _block(text, language="text"):
    fence = chr(96) * 3
    while fence in text:
        fence += chr(96)
    return f"{fence}{language}\n{text.rstrip()}\n{fence}"


def report(r):
    title = {
        "demo": "DEMO MODE (simulated)",
        "live": "LIVE MODE",
        "mixed": "MIXED MODE",
        "inspect": "LOCAL DRAFT",
        "transfer": "CROSS-CHECK · saved inputs and live repair",
        "stopped": "STOPPED",
    }[r.mode]
    lines = [
        f"# AgentCrew Report — {r.spec_title}",
        "",
        f"**{title}** · {r.status.upper()}",
        f"Requested {r.requested_mode} · {r.track} · {r.fix_rounds} repair(s) · {r.elapsed_ms} ms",
        "",
        r.contract,
    ]
    if r.error:
        lines += ["", _block(r.error)]
    if r.fallback_occurred:
        lines += ["", "**FALLBACK OCCURRED**", _block("\n".join(r.fallback_reasons))]
    if r.model:
        lines += ["", "Configured model and endpoint host", _block(f"{r.model} @ {r.endpoint}")]
    lines += ["", "## Provenance", _block("\n".join(f"{k} → {v}" for k, v in r.sources.items()))]
    if "fixture" in r.sources.values():
        lines += ["Bundled drafts and patches are prewritten wherever marked fixture."]
    if r.track == "transfer":
        lines += [
            "",
            "The draft and self-checks come from the saved solo run. Coder-B's probes "
            "come from the paired crew run. Only repairs call a model here. "
            "This follow-up is excluded from the comparison scores.",
        ]
    if r.track in ("crew", "transfer", "inspect") and r.coder_b_enabled and r.comparison:
        c = r.comparison
        lines += [
            "",
            "## Same draft, different tests",
            f"Baseline passed {c['baseline_passed']}/{c['baseline_total']}. "
            f"With Coder-B, {c['passed']}/{c['total']} passed. "
            f"{c['extra_failures']} additional failing input(s).",
            "This compares coverage on a frozen draft. It does not measure solo AI performance.",
        ]
    lines += ["", "## Generated tests (traceability)"]
    for t in r.generated_tests:
        info = f"{t['name']} [{t['origin']}]\n{t['expr']} → {expectation(t)}"
        if t["source_finding"]:
            info += "\n" + t["source_finding"]
        lines += [_block(info)]
    for i, version in enumerate(r.versions):
        suite = version["suite"]
        lines += [
            "",
            f"## Revision {i + 1} · {version['source']} · {suite['engine']}",
            f"SHA-256 {version['sha256']}",
            _block(version["code"], "python"),
            _block("\n".join(version["review"])),
            _block(suite["output"]),
        ]
        if not suite["ok"]:
            lines += [_block(failure_report(suite["rows"]))]
    if len(r.versions) > 1:
        lines += [
            "",
            "## Draft to final",
            _block(diff(r.versions[0]["code"], r.final_code), "diff"),
        ]
    if r.validation:
        lines += [
            "",
            "## External checks after freeze",
            "These checks never entered the repair prompt. Inputs may overlap model proposals.",
        ]
        for label, suite in r.validation.items():
            lines += [
                "",
                f"{label.title()} · {suite['passed']}/{suite['count']}",
                _block(
                    "\n".join(
                        f"{t['status']}  {t['expr']}  expected {expectation(t)}  "
                        f"observed {t['actual']}"
                        for t in suite["rows"]
                    )
                ),
            ]
    lines += [
        "",
        "## Crew timeline",
        _block(
            "\n".join(
                f"{e.seq:02}. {e.elapsed_ms} ms  {e.agent} [{e.kind}] {e.message}" for e in r.events
            )
        ),
    ]
    return "\n".join(lines) + "\n"
