"""Decide how much of a half-typed input is safe to prefill."""

_BOUNDARIES = " \n\t。、．，！？）」"


def stable_prefix(text: str, holdback: int = 8) -> str:
    """Cut the unfinished tail of the input.

    A half-typed word tokenizes differently once completed, and hybrid or sliding-window
    models cannot cheaply roll the KV cache back, so never prefill past a stable point.
    """
    cut = max(text.rfind(c) for c in _BOUNDARIES) + 1
    if len(text) - cut > 4 * holdback:
        cut = len(text) - holdback
    return text[:cut].rstrip()
