"""Calibration maths: agreement, Cohen's kappa, and which criteria drive disagreements."""

from collections import Counter

INCLUDE_LIKE = {"include", "uncertain", "unsure"}


def is_include(decision: str) -> bool:
    """Include vs not-include; 'uncertain' / 'unsure' count as include."""
    return decision in INCLUDE_LIKE


def cohens_kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    """Cohen's kappa for (user_include, model_include) pairs. None when there are no pairs."""
    n = len(pairs)
    if n == 0:
        return None
    both_yes = sum(1 for u, m in pairs if u and m)
    both_no = sum(1 for u, m in pairs if not u and not m)
    observed = (both_yes + both_no) / n
    user_yes = sum(1 for u, _ in pairs if u) / n
    model_yes = sum(1 for _, m in pairs if m) / n
    expected = user_yes * model_yes + (1 - user_yes) * (1 - model_yes)
    if expected >= 1.0:
        # Both always said the same single thing: perfect agreement, or a degenerate table.
        return 1.0 if observed >= 1.0 else 0.0
    return (observed - expected) / (1 - expected)


def kappa_band(kappa: float | None) -> str | None:
    if kappa is None:
        return None
    if kappa < 0.4:
        return "poor"
    if kappa < 0.6:
        return "moderate"
    if kappa < 0.8:
        return "good"
    return "very good"


def criterion_id(criterion_type: str, criterion: str, inclusion: list[str], exclusion: list[str]):
    """'I3' / 'E1' for a criterion's text, or None if it is not in the criteria any more."""
    if criterion_type == "inclusion" and criterion in inclusion:
        return f"I{inclusion.index(criterion) + 1}"
    if criterion_type == "exclusion" and criterion in exclusion:
        return f"E{exclusion.index(criterion) + 1}"
    return None


def disagreement_criteria(
    disagreeing_hits: list[list[dict]], inclusion: list[str], exclusion: list[str]
) -> list[tuple[str, str, int]]:
    """Criteria most often unmet or unclear in disagreeing items: (id, text, count), most first.

    An inclusion criterion counts when it was not confirmed; an exclusion criterion counts when
    it was not refuted.
    """
    counts: Counter[str] = Counter()
    texts: dict[str, str] = {}
    for hits in disagreeing_hits:
        seen: set[str] = set()
        for h in hits:
            cid = criterion_id(
                h.get("criterion_type", ""), h.get("criterion", ""), inclusion, exclusion
            )
            if cid is None or cid in seen:
                continue
            assessment = h.get("assessment")
            flagged = (
                assessment != "confirmed"
                if h["criterion_type"] == "inclusion"
                else assessment != "refuted"
            )
            if flagged:
                seen.add(cid)
                counts[cid] += 1
                texts[cid] = h["criterion"]
    return [(cid, texts[cid], n) for cid, n in counts.most_common()]
