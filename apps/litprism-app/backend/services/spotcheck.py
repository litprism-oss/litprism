"""Human spot-check of model exclusions: sample rules, selection and the miss-rate estimate."""

import math
import random

from enums import ReviewType

# (rate, minimum sample) per review type; absent = off.
DEFAULTS: dict[str, tuple[float, int]] = {
    ReviewType.SYSTEMATIC: (0.10, 50),
    ReviewType.SCOPING: (0.05, 25),
}

# If the overturn rate is at least this on at least MIN_CHECKED checked, suggest checking more.
ADVICE_RATE = 0.05
ADVICE_MIN_CHECKED = 20


def default_settings(review_type: str) -> tuple[float, int] | None:
    return DEFAULTS.get(review_type)


def sample_size(n_excludes: int, rate: float | None, minimum: int | None) -> int:
    """max(rate x excludes, minimum), never more than the excludes there are."""
    if not rate or rate <= 0 or n_excludes <= 0:
        return 0
    return min(n_excludes, max(math.ceil(rate * n_excludes), minimum or 0))


def select_sample(run_id: str, article_ids: list[str], rate: float | None, minimum: int | None):
    """A reproducible random sample: seeded by the run id, independent of input order."""
    k = sample_size(len(article_ids), rate, minimum)
    if k == 0:
        return []
    return random.Random(run_id).sample(sorted(article_ids), k)


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95 % Wilson score interval for a proportion. None when n is 0."""
    if n <= 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def advice(checked: int, overturned: int) -> str | None:
    if checked >= ADVICE_MIN_CHECKED and overturned / checked >= ADVICE_RATE:
        return "expand_sample"
    return None
