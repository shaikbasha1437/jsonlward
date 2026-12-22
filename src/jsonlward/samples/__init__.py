"""Access the bundled sample JSON Lines files."""

from __future__ import annotations

from importlib import resources

SAMPLES = ("planted", "clean")


def sample_bytes(which: str) -> bytes:
    """Return the bytes of the bundled sample named *which* ("planted" or "clean")."""
    if which not in SAMPLES:
        raise ValueError(f"unknown sample {which!r}")
    return resources.files(__package__).joinpath(f"{which}.jsonl").read_bytes()
