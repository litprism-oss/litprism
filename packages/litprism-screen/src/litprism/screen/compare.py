"""Compare screening strategies on bundled benchmark datasets and print a Markdown table.

    python -m litprism.screen.compare data/*.json --strategies baseline,two-pass --model gpt-x

Each dataset file has ``name``, ``criteria`` and ``records`` (title, abstract, label), like
``apps/litprism-app/backend/services/benchmark_data/*.json``. Uses the app's LLM environment
variables and spends real LLM calls.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from dataclasses import dataclass
from pathlib import Path

from litprism.screen.benchmark import Metrics, compute_metrics
from litprism.screen.criteria import Criteria
from litprism.screen.llm import Usage, usage_sink
from litprism.screen.screener import Screener
from litprism.screen.strategies import STRATEGY_NAMES, StrategyConfig, get_strategy


@dataclass
class _Rec:
    id: str
    title: str
    abstract: str | None
    label: bool


@dataclass
class Row:
    dataset: str
    strategy: str
    model: str
    metrics: Metrics
    calls: int
    seconds: float
    held_out: int
    # Metrics of every pass when --repeats > 1 (``metrics`` is then the first pass).
    passes: list[Metrics] | None = None


async def run_one(
    name: str, records: list[_Rec], criteria: Criteria, strategy: str, model: str | None
) -> Row:
    screener = Screener.from_env()
    screener.use_model(model)
    config = StrategyConfig(screener, labels={r.id: r.label for r in records}, pool=list(records))
    usage, started = Usage(), time.monotonic()
    token = usage_sink.set(usage)
    try:
        out = await get_strategy(strategy).screen(records, criteria, config=config)
    finally:
        usage_sink.reset(token)
    metrics = compute_metrics(out.results, {r.id: r.label for r in records}, errors=len(out.errors))
    cfg = screener._config  # noqa: SLF001
    used = getattr(cfg, "model", None) or getattr(cfg, "azure_deployment", "")
    return Row(
        name,
        strategy,
        used,
        metrics,
        screener.calls,
        time.monotonic() - started,
        len(out.excluded_ids),
    )


def load_criteria_file(path: Path) -> dict[str, list[str]]:
    """Reworded criteria from a JSON file: {"inclusion": [...], "exclusion": [...]}."""
    data = json.loads(path.read_text(encoding="utf-8"))
    inclusion = [str(i).strip() for i in data.get("inclusion", [])]
    exclusion = [str(i).strip() for i in data.get("exclusion", [])]
    if not any(inclusion) or not all(inclusion) or not all(exclusion):
        raise SystemExit(f"{path}: needs at least one inclusion criterion and no empty items")
    return {"inclusion": inclusion, "exclusion": exclusion}


def markdown(rows: list[Row], criteria_label: str | None = None) -> str:
    def pct(v: float | None) -> str:
        return "n/a" if v is None else f"{v * 100:.1f}%"

    lines = ["### Screening strategies compared", ""]
    if criteria_label:
        lines += [
            f"Criteria wording: **{criteria_label}** (reworded, not the published wording)",
            "",
        ]
    for name in dict.fromkeys(r.dataset for r in rows):
        lines += [
            f"**{name}**",
            "",
            "| Strategy | Model | Recall | Precision | Work saved | Errors | AI calls | Time | "
            "Left out |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for r in (x for x in rows if x.dataset == name):
            m = r.metrics
            if r.passes and len(r.passes) > 1:
                ps = r.passes
                lines.append(
                    f"| {r.strategy} | {r.model} | {_range([p.recall for p in ps])} | "
                    f"{_range([p.precision for p in ps])} | "
                    f"{_range([p.work_saved for p in ps])} | "
                    f"{sum(p.errors for p in ps) / len(ps):.1f} | {r.calls} | "
                    f"{r.seconds:.0f} s | {r.held_out} |"
                )
                continue
            lines.append(
                f"| {r.strategy} | {r.model} | {pct(m.recall)} | {pct(m.precision)} | "
                f"{pct(m.work_saved)} | {m.errors} | {r.calls} | {r.seconds:.0f} s | "
                f"{r.held_out} |"
            )
        lines.append("")
    lines.append(
        "Recall matters most: a missed study cannot be found again later. "
        "'Left out' = few-shot example records, not scored. "
        "With repeats, each score is mean (min–max) over the passes."
    )
    return "\n".join(lines)


def _range(values: list[float | None]) -> str:
    nums = [v for v in values if v is not None]
    if not nums:
        return "n/a"
    mean = sum(nums) / len(nums)
    if len(nums) == 1:
        return f"{mean * 100:.1f}%"
    return f"{mean * 100:.1f}% ({min(nums) * 100:.1f}–{max(nums) * 100:.1f})"


async def _main(args: argparse.Namespace) -> str:
    strategies = [s.strip() for s in args.strategies.split(",") if s.strip()]
    for s in strategies:
        get_strategy(s)  # fail early on a typo
    rows: list[Row] = []
    reworded = load_criteria_file(args.criteria_file) if args.criteria_file else None
    for path in args.datasets:
        data = json.loads(path.read_text(encoding="utf-8"))
        records = [
            _Rec(str(i), r["title"], (r.get("abstract") or None), bool(r["label"]))
            for i, r in enumerate(data["records"])
        ]
        criteria = Criteria(**(reworded or data["criteria"]))
        for s in strategies:
            passes = [
                await run_one(data["name"], records, criteria, s, args.model or None)
                for _ in range(args.repeats)
            ]
            row = passes[0]
            row.passes = [p.metrics for p in passes]
            row.calls = sum(p.calls for p in passes)
            row.seconds = sum(p.seconds for p in passes)
            rows.append(row)
    label = (args.criteria_label or "").strip() or ("Reworded criteria" if reworded else None)
    return markdown(rows, label)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("datasets", nargs="+", type=Path)
    ap.add_argument("--strategies", default=",".join(STRATEGY_NAMES))
    ap.add_argument("--model", default="")
    ap.add_argument(
        "--repeats",
        type=int,
        default=1,
        choices=range(1, 6),
        help="screen each dataset this many times and report mean (min-max)",
    )
    ap.add_argument(
        "--criteria-file",
        type=Path,
        help='JSON {"inclusion": [...], "exclusion": [...]} to screen with instead of each '
        "dataset's published criteria (labels never change)",
    )
    ap.add_argument("--criteria-label", default="", help="short name for the reworded criteria")
    ap.add_argument("--out", type=Path, help="also write the Markdown report here")
    args = ap.parse_args()
    report = asyncio.run(_main(args))
    print(report)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
