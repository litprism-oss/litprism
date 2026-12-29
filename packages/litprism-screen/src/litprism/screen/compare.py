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


def markdown(rows: list[Row]) -> str:
    def pct(v: float | None) -> str:
        return "n/a" if v is None else f"{v * 100:.1f}%"

    lines = ["### Screening strategies compared", ""]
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
            lines.append(
                f"| {r.strategy} | {r.model} | {pct(m.recall)} | {pct(m.precision)} | "
                f"{pct(m.work_saved)} | {m.errors} | {r.calls} | {r.seconds:.0f} s | "
                f"{r.held_out} |"
            )
        lines.append("")
    lines.append(
        "Recall matters most: a missed study cannot be found again later. "
        "'Left out' = few-shot example records, not scored."
    )
    return "\n".join(lines)


async def _main(args: argparse.Namespace) -> str:
    strategies = [s.strip() for s in args.strategies.split(",") if s.strip()]
    for s in strategies:
        get_strategy(s)  # fail early on a typo
    rows: list[Row] = []
    for path in args.datasets:
        data = json.loads(path.read_text(encoding="utf-8"))
        records = [
            _Rec(str(i), r["title"], (r.get("abstract") or None), bool(r["label"]))
            for i, r in enumerate(data["records"])
        ]
        criteria = Criteria(**data["criteria"])
        for s in strategies:
            rows.append(await run_one(data["name"], records, criteria, s, args.model or None))
    return markdown(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("datasets", nargs="+", type=Path)
    ap.add_argument("--strategies", default=",".join(STRATEGY_NAMES))
    ap.add_argument("--model", default="")
    ap.add_argument("--out", type=Path, help="also write the Markdown report here")
    args = ap.parse_args()
    report = asyncio.run(_main(args))
    print(report)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
