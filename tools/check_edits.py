"""Post-hoc checks of the three separate Codex revisions, outside both model studies."""

from __future__ import annotations

import itertools
import random

from agentcrew.patchlab import _outcome, _parse
from agentcrew.rebuild import followup, sample


def locker_cases():
    """Simulate installing one locker at a time over the entire declared domain."""
    installed = capacity = 0
    for count in range(10001):
        while capacity < count:
            installed += 1
            if installed % 4:
                capacity += 6
        yield count, installed


def visit_cases():
    """Sort each ID by its final timestamp across all short histories on this alphabet."""
    ids = ["", "  ", "q", "Q ", "ß", "SS", "B", "東京"]
    for size in range(5):
        for items in itertools.product(ids, repeat=size):
            latest = {}
            for i, value in enumerate(items):
                if value.strip():
                    latest[value.strip().casefold()] = (i, value.strip())
            yield list(items), [v for _, v in sorted(latest.values(), reverse=True)[:3]]


def calendar_cases():
    """Count the occupied bits of a sixty-bit calendar."""
    rng = random.Random(7734)
    marks = [0, 1, 17, 29, 59, 60]
    cases = [list(row) for n in range(4) for row in itertools.product(marks, repeat=n)]
    cases.extend([rng.randint(0, 60) for _ in range(rng.randint(0, 12))] for _ in range(700))
    for times in cases:
        mask = 0
        for start, end in zip(times[::2], times[1::2], strict=False):
            if end > start:
                mask |= (1 << end) - (1 << start)
        yield times, mask.bit_count()


def main():
    for label, generate in (
        ("dispatch", locker_cases),
        ("recent", visit_cases),
        ("minutes", calendar_cases),
    ):
        source = sample(label)["request"]["reference"]
        programs = [_parse(source), _parse(followup(label))]
        count = 0
        for value, expected in generate():
            for program in programs:
                observed = _outcome(program, value)
                if (
                    type(observed.get("value")) is not type(expected)
                    or observed["value"] != expected
                ):
                    raise ValueError(f"{label} disagreed with the additional check on {value!r}")
            count += 1
        print(f"{label}  {count} checks matched the reference and the separate Codex edit")


if __name__ == "__main__":
    main()
