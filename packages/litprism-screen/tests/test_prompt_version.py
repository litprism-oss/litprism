"""Guards PROMPT_VERSION: it must change whenever the prompt text changes."""

import hashlib

from litprism.screen.prompts import _CONSERVATISM, _PROMPT_TEMPLATE, PROMPT_VERSION

# (PROMPT_VERSION, sha256 of the template + conservatism text) as last reviewed.
_EXPECTED = ("1", "900328b3c8341470bf320e6e781b414df94978d3b33bdc116a0140f19e5f9260")


def _digest() -> str:
    text = _PROMPT_TEMPLATE + "".join(f"{k.value}={v}" for k, v in sorted(_CONSERVATISM.items()))
    return hashlib.sha256(text.encode()).hexdigest()


def test_prompt_version_tracks_prompt_text():
    version, digest = _EXPECTED
    if _digest() != digest:
        assert version != PROMPT_VERSION, (
            "Prompt text changed: bump PROMPT_VERSION in prompts.py, then update _EXPECTED "
            f"here to ({PROMPT_VERSION!r}, {_digest()!r})"
        )
    assert version == PROMPT_VERSION, "Update _EXPECTED to match PROMPT_VERSION"
