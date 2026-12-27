"""Bundled corrected examples. Demo repairs only."""

import math


def word_count(text: str) -> dict[str, int]:
    """Count word frequencies, case-insensitively, ignoring extra spaces."""
    counts: dict[str, int] = {}
    for word in text.lower().split():
        counts[word] = counts.get(word, 0) + 1
    return counts


def clean_checkins(rows: list[str]) -> list[str]:
    """Keep the first spelling of each nonblank ID."""
    seen = set()
    result = []
    for row in rows:
        name = row.strip()
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            result.append(name)
    return result


def fibonacci(n: int) -> int:
    """Return the n-th Fibonacci number. Raises ValueError for n < 0."""
    if not isinstance(n, int) or isinstance(n, bool):
        raise TypeError("n must be an int")
    if n < 0:
        raise ValueError("n must be non-negative")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def fizzbuzz(n: int) -> list[str]:
    """Return FizzBuzz entries for 1..n (multiples of 15 -> 'FizzBuzz')."""
    if n < 0:
        raise ValueError("n must be non-negative")
    out: list[str] = []
    for i in range(1, n + 1):
        if i % 15 == 0:
            out.append("FizzBuzz")
        elif i % 3 == 0:
            out.append("Fizz")
        elif i % 5 == 0:
            out.append("Buzz")
        else:
            out.append(str(i))
    return out


def is_palindrome(s: str) -> bool:
    """True if s reads the same forwards/backwards, ignoring case,
    spaces and punctuation."""
    cleaned = "".join(ch.lower() for ch in s if ch.isalnum())
    return cleaned == cleaned[::-1]


def is_prime(n: int) -> bool:
    """Return True if n is prime. n < 2 is never prime."""
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    for i in range(3, int(math.isqrt(n)) + 1, 2):
        if n % i == 0:
            return False
    return True


def factorial(n: int) -> int:
    """Return n!. Raises ValueError for negative n."""
    if n < 0:
        raise ValueError("factorial is undefined for negative numbers")
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result
