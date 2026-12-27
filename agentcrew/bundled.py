"""Recognize the exact bundled evidence behind the fixed workbench narrative.

Different whitespace and property order are harmless. Keep the expected label
separate from the read path so a mix-up cannot change both. These fingerprints
detect accidental substitutions. They do not authenticate a model or provider.
"""

import hashlib
import json

from ._record_ids import PINNED
from .probes import parse_object


def fingerprint(record):
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def read_bundled(root, name):
    if name not in PINNED:
        raise ValueError("Unknown bundled record.")
    try:
        path = root / name
        if path.stat().st_size > 2_000_000:
            raise ValueError
        data = parse_object(path.read_text(encoding="utf-8-sig"))
        if fingerprint(data) != PINNED[name]:
            raise ValueError
    except (OSError, ValueError, RecursionError):
        raise ValueError(f"Restore the original bundled record: {name}.") from None
    return data
