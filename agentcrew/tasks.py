"""Built-in teaching fixtures and Python function contracts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from inspect import getsource

from . import drafts, solutions


@dataclass
class TestCase:
    expr: str
    expected_repr: str
    raises: str = ""  # exception class name, if it should raise
    origin: str = "tester-baseline"  # or "coder-b:<finding-id>"
    source_finding: str = ""  # Coder-B finding text, for traceability


@dataclass
class EdgeFinding:
    """One Coder-B edge-case finding plus the probe Tester turns into a test."""

    id: str
    text: str
    expr: str
    expected_repr: str = ""
    raises: str = ""

    def to_test_case(self) -> TestCase:
        return TestCase(
            expr=self.expr,
            expected_repr=self.expected_repr,
            raises=self.raises,
            origin=f"coder-b:{self.id}",
            source_finding=self.text,
        )


@dataclass
class TaskSpec:
    """A concrete, executable interpretation of the user's request (Demo)."""

    title: str
    function_name: str
    description: str
    tests: list[TestCase]  # Tester baseline tests only
    edge_findings: list[EdgeFinding]  # Coder-B findings -> generated tests
    parameter: str = "n"
    validation: tuple[TestCase, ...] = ()  # scored only after revisions are frozen

    @property
    def draft_code(self):
        return getsource(getattr(drafts, self.function_name)).replace("\r\n", "\n")

    @property
    def final_code(self):
        prefix = "import math\n\n\n" if self.function_name == "is_prime" else ""
        return prefix + getsource(getattr(solutions, self.function_name)).replace("\r\n", "\n")

    @property
    def signature(self) -> str:
        return f"{self.function_name}({self.parameter})"

    @property
    def edge_cases(self) -> list[str]:
        return [f.text for f in self.edge_findings]


def _f(fid: str, text: str, expr: str, expected: str = "", raises: str = "") -> EdgeFinding:
    return EdgeFinding(id=fid, text=text, expr=expr, expected_repr=expected, raises=raises)


_TEMPLATES: list[tuple[tuple[str, ...], TaskSpec]] = [
    (
        ("fibonacci", "fib"),
        TaskSpec(
            title="Fibonacci function",
            function_name="fibonacci",
            description="Return Fibonacci number n, starting with F(0)=0 and F(1)=1. "
            "Use iteration. Raise TypeError for bool or non-integers, "
            "ValueError for negative integers.",
            tests=[
                TestCase("fibonacci(0)", "0"),
                TestCase("fibonacci(1)", "1"),
                TestCase("fibonacci(10)", "55"),
                TestCase("fibonacci(20)", "6765"),
            ],
            edge_findings=[
                _f(
                    "fib-negative",
                    "negative input must raise ValueError",
                    "fibonacci(-1)",
                    raises="ValueError",
                ),
                _f(
                    "fib-bool",
                    "bool is a subclass of int and must be rejected",
                    "fibonacci(True)",
                    raises="TypeError",
                ),
            ],
        ),
    ),
    (
        ("fizzbuzz", "fizz buzz"),
        TaskSpec(
            title="FizzBuzz sequence",
            function_name="fizzbuzz",
            description="Return a list of strings for 1 through n. Multiples of 3 are Fizz, "
            "of 5 Buzz, of both FizzBuzz. Zero gives []. Raise ValueError for negatives.",
            tests=[TestCase("fizzbuzz(5)", "['1', '2', 'Fizz', '4', 'Buzz']")],
            edge_findings=[
                _f(
                    "fizz-15",
                    "multiples of 15 must be checked before 3 and 5",
                    "fizzbuzz(15)[14]",
                    "'FizzBuzz'",
                ),
                _f("fizz-zero", "n=0 returns an empty list", "fizzbuzz(0)", "[]"),
            ],
        ),
    ),
    (
        ("palindrome",),
        TaskSpec(
            title="Palindrome checker",
            function_name="is_palindrome",
            description="Check whether a string is a palindrome, ignoring case and punctuation.",
            tests=[
                TestCase("is_palindrome('racecar')", "True"),
                TestCase("is_palindrome('hello')", "False"),
            ],
            edge_findings=[
                _f("pal-case", "case-insensitive comparison", "is_palindrome('Racecar')", "True"),
                _f(
                    "pal-punct",
                    "ignore spaces and punctuation",
                    "is_palindrome('A man, a plan, a canal: Panama')",
                    "True",
                ),
            ],
        ),
    ),
    (
        ("prime",),
        TaskSpec(
            title="Primality test",
            function_name="is_prime",
            description="Return True if n is a prime number.",
            tests=[
                TestCase("is_prime(2)", "True"),
                TestCase("is_prime(17)", "True"),
                TestCase("is_prime(91)", "False"),
                TestCase("is_prime(97)", "True"),
            ],
            edge_findings=[
                _f("prime-one", "1 is not prime", "is_prime(1)", "False"),
                _f(
                    "prime-zero-neg", "0 and negative numbers are not prime", "is_prime(0)", "False"
                ),
            ],
        ),
    ),
    (
        ("factorial",),
        TaskSpec(
            title="Factorial function",
            function_name="factorial",
            description="Return n! for integer n >= 0, including 0! = 1. Raise ValueError for negatives.",
            tests=[TestCase("factorial(1)", "1"), TestCase("factorial(5)", "120")],
            edge_findings=[
                _f("fact-zero", "0! = 1", "factorial(0)", "1"),
                _f(
                    "fact-negative",
                    "negative input must raise ValueError",
                    "factorial(-3)",
                    raises="ValueError",
                ),
            ],
        ),
    ),
]

_GENERIC = TaskSpec(
    title="Word counter",
    function_name="word_count",
    description="Map lowercased words to counts. Split on whitespace, ignore empty fields "
    "and retain punctuation. Return a plain dict.",
    tests=[
        TestCase("word_count('a b a')", "{'a': 2, 'b': 1}"),
        TestCase("word_count('Hello hello')", "{'hello': 2}"),
    ],
    edge_findings=[
        _f(
            "wc-multi-space",
            "multiple spaces must not create empty-string words",
            "word_count('Hello  hello')",
            "{'hello': 2}",
        ),
        _f("wc-empty", "empty text returns {}", "word_count('')", "{}"),
    ],
)

_CHECKINS = TaskSpec(
    title="Event check-ins",
    function_name="clean_checkins",
    parameter="rows",
    description="Clean a list of attendee IDs. Trim whitespace, discard blanks and "
    "deduplicate using casefold(). Keep the first trimmed spelling and order. "
    "Return a list of strings. Never drop leading zeros.",
    tests=[
        TestCase("clean_checkins(['Kai', 'Jo'])", "['Kai', 'Jo']"),
        TestCase("clean_checkins(['08', '08', '7'])", "['08', '7']"),
        TestCase("clean_checkins([])", "[]"),
    ],
    edge_findings=[
        _f(
            "repeat-id",
            "A second scan with different casing must not add a guest.",
            "clean_checkins(['A17', 'a17', 'B02'])",
            "['A17', 'B02']",
        ),
        _f(
            "empty-row",
            "Blank cells and surrounding whitespace skew the headcount.",
            "clean_checkins(['  Zoe ', ' ', '', 'Kai'])",
            "['Zoe', 'Kai']",
        ),
        _f(
            "zero-prefix",
            "Zero-padded IDs must stay distinct.",
            "clean_checkins(['007', '7'])",
            "['007', '7']",
        ),
    ],
)

# These separate checks never influence drafting, repairs or selection of a patch.
_VALIDATION = {
    "clean_checkins": (
        TestCase("clean_checkins([' X2', 'x2 ', 'X3'])", "['X2', 'X3']"),
        TestCase(r"clean_checkins(['\t', '001', '1', '  '])", "['001', '1']"),
        TestCase("clean_checkins(['Groß', 'GROSS', 'Lee'])", "['Groß', 'Lee']"),
    ),
    "fibonacci": (
        TestCase("fibonacci(-7)", "", "ValueError"),
        TestCase("fibonacci(False)", "", "TypeError"),
        TestCase("fibonacci(12)", "144"),
    ),
    "fizzbuzz": (
        TestCase("fizzbuzz(30)[29]", "'FizzBuzz'"),
        TestCase("fizzbuzz(16)[15]", "'16'"),
        TestCase("fizzbuzz(9)[8]", "'Fizz'"),
    ),
    "is_palindrome": (
        TestCase("is_palindrome('Aba')", "True"),
        TestCase("is_palindrome('Never odd or even!')", "True"),
        TestCase("is_palindrome('python')", "False"),
    ),
    "is_prime": (
        TestCase("is_prime(-7)", "False"),
        TestCase("is_prime(49)", "False"),
        TestCase("is_prime(3)", "True"),
    ),
    "factorial": (
        TestCase("factorial(-1)", "", "ValueError"),
        TestCase("factorial(2)", "2"),
        TestCase("factorial(6)", "720"),
    ),
    "word_count": (
        TestCase("word_count('  Lab  lab   ')", "{'lab': 2}"),
        TestCase(r"word_count('x\ty')", "{'x': 1, 'y': 1}"),
        TestCase("word_count('X y Y')", "{'x': 1, 'y': 2}"),
    ),
}
_TEMPLATES.insert(0, (("check-in", "checkin", "attendance", "attendee", "签到"), _CHECKINS))
_TEMPLATES.append(
    (("word count", "word_count", "word counter", "word frequencies", "词频"), _GENERIC)
)
SPECS = {spec.function_name: spec for _, spec in _TEMPLATES}
for _item in SPECS.values():
    _item.validation = _VALIDATION[_item.function_name]
SPECS["is_palindrome"].parameter = "s"
SPECS["word_count"].parameter = "text"


def resolve(task: str) -> TaskSpec:
    """Choose a real contract. Never silently change a median task into word count."""
    normalized = task.strip().lower()
    if normalized in SPECS:
        return SPECS[normalized]
    matches = []
    for aliases, spec in _TEMPLATES:
        for term in (*aliases, spec.function_name, spec.title.lower()):
            if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"s?(?![a-z0-9])", normalized):
                matches.append(spec)
                break
    if len(matches) == 1:
        return matches[0]
    raise ValueError("Choose exactly one supported contract: " + ", ".join(SPECS))


def mock_spec_for(task: str) -> TaskSpec:
    """Legacy fixture lookup. Actual runs use resolve(), which rejects ambiguity."""
    try:
        return resolve(task)
    except ValueError:
        return _GENERIC


def catalog() -> list[dict]:
    return [
        dict(
            key=s.function_name,
            title=s.title,
            signature=s.signature,
            description=s.description,
            draft=s.draft_code,
        )
        for s in SPECS.values()
    ]
