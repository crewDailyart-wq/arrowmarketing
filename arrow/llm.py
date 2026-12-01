"""LLM interface.

Every layer talks to an ``LLM`` protocol, so the offline stub used in tests and
demos can be swapped for a real model (e.g. Claude via the Anthropic API)
without touching the rest of the code.
"""

from __future__ import annotations

import hashlib
from typing import Protocol


class LLM(Protocol):
    def complete(self, prompt: str, *, system: str = "") -> str: ...


class OfflineLLM:
    """Deterministic stand-in for a real model.

    It does not "understand" anything; it produces stable, template-based text
    so the pipeline can run end to end without network access or API keys.
    """

    def complete(self, prompt: str, *, system: str = "") -> str:
        digest = hashlib.sha256((system + prompt).encode()).hexdigest()[:6]
        first_line = prompt.strip().splitlines()[0] if prompt.strip() else ""
        return f"[offline-{digest}] {first_line[:160]}"
