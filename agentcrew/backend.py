"""Optional Chat Completions transport. No remote access in Demo/Inspect."""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # do not forward a bearer token


class LLMBackend:
    def __init__(self, *, seed=41):
        self.seed = seed
        self.api_key = os.environ.get("AGENTCREW_API_KEY", "").strip()
        self.base = os.environ.get("AGENTCREW_API_BASE", "https://api.openai.com/v1").rstrip("/")
        self.model = os.environ.get("AGENTCREW_MODEL", "gpt-4o-mini")
        self.local = os.environ.get("AGENTCREW_LOCAL") == "1"
        self.structured = os.environ.get("AGENTCREW_SCHEMA", "1" if self.local else "0") == "1"
        self._thread = threading.local()

    @property
    def enabled(self):
        return bool(self.api_key or getattr(self, "local", False))

    @property
    def endpoint(self):
        p = urllib.parse.urlsplit(self.base)
        local = p.hostname in ("127.0.0.1", "::1", "localhost")
        if (
            not p.hostname
            or p.username is not None
            or p.password is not None
            or p.query
            or p.fragment
            or p.scheme not in ("http", "https")
            or (p.scheme != "https" and not local)
            or (self.local and not local)
        ):
            raise ValueError("Use an HTTPS endpoint or a loopback local server")
        return p.hostname

    def build_payload(self, system, user):
        return {
            "model": self.model,
            "temperature": 0.1,
            "max_tokens": 640,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }

    def chat(self, system, user, timeout=60, *, schema=None):
        self._thread.usage = {}
        if not self.enabled:
            raise RuntimeError("Model not configured")
        endpoint = self.endpoint
        if not re.fullmatch(r"[-a-zA-Z0-9._/:+]{1,110}", self.model):
            raise ValueError("Invalid model name")
        headers = {"Content-Type": "application/json"}
        if self.api_key and not self.local:
            headers["Authorization"] = "Bearer " + self.api_key
        payload = self.build_payload(system, user)
        if schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "cases", "strict": True, "schema": schema},
            }
        if self.local:
            payload["seed"] = self.seed
        request = urllib.request.Request(
            self.base + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        handlers = [NoRedirect()]
        if endpoint in ("localhost", "127.0.0.1", "::1"):
            handlers.append(urllib.request.ProxyHandler({}))
        with urllib.request.build_opener(*handlers).open(request, timeout=timeout) as resp:
            raw = resp.read(131073)
        if len(raw) > 131072:
            raise ValueError("Response size exceeded")
        answer = json.loads(raw)
        choice = answer["choices"][0]
        if choice.get("finish_reason") in ("length", "content_filter"):
            raise ValueError("Incomplete model answer")
        text = choice["message"]["content"]
        if not isinstance(text, str) or not text.strip() or len(text) > 16000:
            raise ValueError("Invalid message content")
        usage = answer.get("usage") or {}
        self._thread.usage = {
            k: v
            for k, v in usage.items()
            if k in ("prompt_tokens", "completion_tokens") and type(v) is int
        }
        return text

    def usage(self):
        return getattr(getattr(self, "_thread", None), "usage", {})


def safe_reason(exc):
    """Provider errors can contain API keys, endpoints and prompts."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code}"
    if isinstance(exc, (TimeoutError,)):
        return "model deadline exceeded"
    if isinstance(exc, (OSError, urllib.error.URLError)):
        return "connection unavailable"
    if isinstance(exc, (ValueError, SyntaxError, KeyError, IndexError, TypeError, RecursionError)):
        return "invalid or incompatible response"
    return "provider unavailable"


CODE_RULES = (
    "Reply with one Python function and no other text. Use one positional parameter, "
    "simple loops, assignments, if/else, int, str, bool, range, len, list, dict, set, "
    "ordinary string methods, .append, .add, .get, isinstance and raise TypeError or "
    "ValueError when specified. No imports, decorators, recursion, I/O, f-strings, "
    "regex, helpers, external state or tests. Respect the exact function name."
)


def plan_request(spec):
    return (
        "You are the Planner agent. Give two concise instructions, one to Coder-A "
        "on implementation and one to Coder-B on independent checks. "
        "Do not provide source or specific test inputs. Limit 60 words.",
        f"Contract for {spec.signature}\n{spec.description}",
    )


def code_request(spec, plan):
    return (
        "You are Coder-A in a coding crew. " + CODE_RULES,
        f"Implement {spec.signature}.\n{spec.description}\nPlanner guidance\n{plan}",
    )


def case_schema(spec, edge):
    text = {"type": "string", "maxLength": 80}
    number = {"type": "integer", "minimum": -100, "maximum": 100}
    field = {
        "clean_checkins": {
            "type": "array",
            "items": {"type": "string", "maxLength": 16},
            "maxItems": 6,
        },
        "word_count": text,
        "is_palindrome": text,
        "fibonacci": {"anyOf": [number, {"type": "boolean"}, {"type": "string", "maxLength": 32}]},
    }.get(spec.function_name, number)
    return batch_schema(field, edge)


def batch_schema(field, edge):
    """Build the same bounded three-case response envelope for a specified argument type."""
    properties = {}
    if edge:
        properties = {
            "id": {"type": "string", "pattern": "^[a-zA-Z][a-zA-Z0-9_-]{0,25}$"},
            "finding": {"type": "string", "minLength": 1, "maxLength": 125},
        }
    properties["input"] = field
    item = {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"cases": {"type": "array", "items": item, "minItems": 3, "maxItems": 3}},
        "required": ["cases"],
        "additionalProperties": False,
    }


def input_domain(spec, *, structured=False):
    if structured:
        return {
            "clean_checkins": "a JSON array of 0 to 6 strings, each at most 16 characters",
            "is_palindrome": "one string of at most 80 characters",
            "word_count": "one string of at most 80 characters",
            "fibonacci": "one integer from -100 to 100, a boolean, or a string of at most 32 characters",
        }.get(spec.function_name, "one integer from -100 to 100")
    # Keep the original free-form prompt reconstructible for archived traces.
    return {
        "clean_checkins": "a JSON array of up to 24 short strings per input",
        "is_palindrome": "one string",
        "word_count": "one string",
        "fibonacci": "one integer from -100 to 100, a boolean, a string, or a float",
    }.get(spec.function_name, "one integer from -100 to 100")


def probes_request(spec, plan, *, edge, structured=False):
    domain = input_domain(spec, structured=structured)
    if edge:
        role = (
            "You are Coder-B, the independent edge-case reviewer. Give exactly 3 "
            "distinct tricky inputs that would expose different mistakes. "
            'Use a JSON array with objects like {"id":"short-slug","finding":"a concise '
            'description of the risk","input":VALUE}. Use unique ASCII ids.'
        )
    else:
        role = (
            "You are the Tester agent. Choose 3 distinct typical inputs. "
            'Return a JSON array with objects of the form {"input":VALUE}.'
        )
    return (
        role + ' Wrap the array as {"cases":[...]}. JSON only. Use short examples. '
        "Replace VALUE with " + domain + ". Do not predict the "
        "output. The local contract checker derives it independently.",
        f"Contract for {spec.signature}\n{spec.description}\nPlan\n{plan}",
    )


def patch_request(spec, code, feedback, solo=False):
    role = (
        "You are the original solo programmer." if solo else "You are Coder-A fixing failing tests."
    )
    return (
        role + " Change the line responsible for the observed failure. "
        "Apply any relevant reviewer diagnosis. Do not repeat the failing function or "
        "hardcode individual examples. " + CODE_RULES,
        f"Contract for {spec.signature}\n{spec.description}\nCurrent function\n"
        f"{code}\nFailed checks only\n{feedback}",
    )
