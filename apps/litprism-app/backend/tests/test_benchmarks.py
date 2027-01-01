"""Built-in benchmark datasets: seeding, API and the Celery task logic."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from db.models import BenchmarkDataset, BenchmarkRecord, BenchmarkRun
from litprism.screen.models import ScreeningResult
from services.benchmarks import seed_datasets
from sqlalchemy import func, select


async def test_seed_is_idempotent_and_complete(db):
    first = await seed_datasets(db)
    assert first == 4
    assert await seed_datasets(db) == 0
    ds = (await db.execute(select(BenchmarkDataset))).scalars().all()
    assert len(ds) == first
    for d in ds:
        n = await db.scalar(
            select(func.count())
            .select_from(BenchmarkRecord)
            .where(BenchmarkRecord.dataset_id == d.id)
        )
        assert n == d.record_count == 150 and d.relevant_count >= 29


async def test_list_and_start_benchmark(client, db):
    await seed_datasets(db)
    listing = (await client.get("/benchmarks")).json()
    assert len(listing) == 4 and listing[0]["latest_run"] is None

    with patch("api.benchmarks.run_benchmark.delay") as delay:
        resp = await client.post(f"/benchmarks/{listing[0]['slug']}/run")
        assert resp.status_code == 202, resp.text
        delay.assert_called_once_with(resp.json()["id"])
        again = await client.post(f"/benchmarks/{listing[1]['slug']}/run")
        assert again.status_code == 409  # one at a time

    run = (await client.get(f"/benchmarks/runs/{resp.json()['id']}")).json()
    assert run["status"] == "pending" and run["total"] == 150


async def test_unknown_benchmark_is_404(client, db):
    await seed_datasets(db)
    assert (await client.post("/benchmarks/nope/run")).status_code == 404


async def test_task_scores_the_run(db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(dataset_id=ds.id, status="pending", total=ds.record_count)
    db.add(run)
    await db.commit()

    async def fake_batch(articles, criteria, stage):
        # Keeps every record that mentions "adults", excludes the rest.
        out = [
            ScreeningResult(
                article_id=a.id,
                decision="include" if "adults" in (a.abstract or "") else "exclude",
                confidence=0.9,
                reasoning="x",
                criteria_hits=[],
                model_used="fake-model",
                llm_provider="fake",
                stage="abstract",
                screened_at=datetime.now(UTC),
            )
            for a in articles
        ]
        return out, []

    screener = MagicMock()
    screener.calls = 150
    screener.ascreen_batch = fake_batch
    from tasks import benchmark as task

    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)

    await db.refresh(run)
    assert run.status == "completed", run.error
    assert run.processed == 150 and run.model_used == "fake-model"
    assert run.metrics["n"] == 150 and run.metrics["recall"] is not None
    assert run.metrics["kept"] + (run.metrics["n"] - run.metrics["kept"]) == 150
    assert len(run.metrics["missed_records"]) == min(10, run.metrics["missed"])


class _Ctx:
    """Lets the task reuse the test session instead of opening its own."""

    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *exc):
        return False


async def test_seed_removes_datasets_that_are_no_longer_bundled(db):
    await seed_datasets(db)
    db.add(
        BenchmarkDataset(
            slug="old", name="Old", description="x", criteria={}, record_count=0, relevant_count=0
        )
    )
    await db.commit()
    await seed_datasets(db)
    slugs = set((await db.execute(select(BenchmarkDataset.slug))).scalars())
    assert "old" not in slugs and len(slugs) == 4


async def test_seed_refreshes_criteria_of_existing_datasets(db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    ds.criteria = {"inclusion": ["stale"], "exclusion": []}
    await db.commit()
    await seed_datasets(db)
    await db.refresh(ds)
    assert ds.criteria["inclusion"] != ["stale"]


def test_benchmark_screens_through_the_same_path_as_a_review():
    """Same Screener (retry rule, concurrency, temperature and seed) so the numbers compare."""
    import inspect

    import tasks.benchmark as benchmark
    import tasks.screening as screening
    from litprism.screen import strategies

    for module in (benchmark, screening):
        source = inspect.getsource(module)
        assert "Screener.from_env()" in source  # default config and concurrency, no overrides
        assert "litellm.acompletion" not in source and "call_llm" not in source
    assert "ascreen_batch(" in inspect.getsource(screening)
    # The benchmark's baseline strategy is the very call a review makes.
    assert "strategy.screen(" in inspect.getsource(benchmark)
    assert "ascreen_batch(" in inspect.getsource(strategies.Baseline)


async def test_start_with_strategy_model_and_estimate(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    with patch("api.benchmarks.run_benchmark.delay"):
        resp = await client.post(
            f"/benchmarks/{slug}/run", json={"strategy": "two-pass", "model": " gemini-x "}
        )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    with_abstract = await db.scalar(
        select(func.count())
        .select_from(BenchmarkRecord)
        .where(BenchmarkRecord.abstract.is_not(None))
        .where(BenchmarkRecord.dataset_id == (await db.get(BenchmarkRun, body["id"])).dataset_id)
    )
    assert body["strategy"] == "two-pass" and body["model"] == "gemini-x"
    assert body["estimated_calls"] == with_abstract * 2


async def test_unknown_strategy_is_422(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    resp = await client.post(f"/benchmarks/{slug}/run", json={"strategy": "magic"})
    assert resp.status_code == 422


async def test_task_runs_the_strategy_and_records_cost(db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(
        dataset_id=ds.id, status="pending", total=ds.record_count, strategy="few-shot"
    )
    db.add(run)
    await db.commit()

    async def fake_one(article, criteria, stage, *, seed=None, examples=None):
        assert examples and len(examples) == 6
        return ScreeningResult(
            article_id=article.id,
            decision="include",
            confidence=0.9,
            reasoning="x",
            criteria_hits=[],
            model_used="fake-model",
            llm_provider="fake",
            stage="abstract",
            screened_at=datetime.now(UTC),
        )

    screener = MagicMock()
    screener.calls = 140
    screener._screen_one = fake_one
    from tasks import benchmark as task

    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)

    await db.refresh(run)
    assert run.status == "completed", run.error
    assert run.excluded_from_scoring == 6 and run.metrics["n"] == 144
    assert run.calls == 140 and run.duration_seconds is not None
    assert run.input_tokens is None  # the fake provider reported no tokens


async def test_compare_returns_latest_completed_run_per_strategy(client, db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()

    def mk(strategy, recall, when, status="completed"):
        return BenchmarkRun(
            dataset_id=ds.id,
            status=status,
            strategy=strategy,
            model_used="m1",
            metrics={"recall": recall, "work_saved": 0.5},
            completed_at=datetime(2026, 12, when, tzinfo=UTC),
        )

    db.add_all(
        [
            mk("baseline", 0.80, 1),
            mk("baseline", 0.90, 2),
            mk("baseline", 0.10, 3, status="failed"),
            mk("two-pass", 0.95, 2),
        ]
    )
    await db.commit()
    rows = (await client.get("/benchmarks/compare")).json()
    got = {r["strategy"]: r["metrics"]["recall"] for r in rows}
    assert got == {"baseline": 0.90, "two-pass": 0.95}


async def test_escalation_needs_a_different_stronger_model(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    with patch("api.benchmarks.run_benchmark.delay"):
        missing = await client.post(f"/benchmarks/{slug}/run", json={"strategy": "escalate"})
        same = await client.post(
            f"/benchmarks/{slug}/run",
            json={"strategy": "escalate", "model": "m1", "escalation_model": "m1"},
        )
        ok = await client.post(
            f"/benchmarks/{slug}/run",
            json={"strategy": "two-pass-escalate", "model": "m1", "escalation_model": " m2 "},
        )
        ignored = await client.post(
            f"/benchmarks/{slug}/run", json={"strategy": "baseline", "escalation_model": "m2"}
        )
    assert missing.status_code == 422 and "stronger model" in missing.json()["detail"]
    assert same.status_code == 422 and "different" in same.json()["detail"]
    assert ok.status_code == 202, ok.text
    body = ok.json()
    assert body["escalation_model"] == "m2" and "stronger-model call" in body["escalation_note"]
    assert ignored.status_code in (202, 409)  # 409 only because `ok` is still running


async def test_escalation_default_model_comes_from_the_environment(client, db):
    await seed_datasets(db)
    listing = (await client.get("/benchmarks")).json()
    assert listing[0]["default_escalation_model"] is None
    with (
        patch("api.benchmarks.settings.llm_escalation_model", "env-strong"),
        patch("api.benchmarks.run_benchmark.delay"),
    ):
        assert (await client.get("/benchmarks")).json()[0]["default_escalation_model"] == (
            "env-strong"
        )
        resp = await client.post(
            f"/benchmarks/{listing[0]['slug']}/run", json={"strategy": "escalate", "model": "m1"}
        )
    assert resp.status_code == 202 and resp.json()["escalation_model"] == "env-strong"


async def test_task_counts_escalated_records(db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(
        dataset_id=ds.id,
        status="pending",
        total=ds.record_count,
        strategy="escalate",
        escalation_model="strong",
    )
    db.add(run)
    await db.commit()

    async def fake_screen(articles, criteria, *, config):
        from litprism.screen.strategies import StrategyRun

        assert config.escalation_model == "strong"
        out = [
            ScreeningResult(
                article_id=a.id,
                decision="exclude",
                confidence=0.9,
                reasoning="x",
                criteria_hits=[],
                model_used="cheap → strong" if i % 2 else "cheap",
                llm_provider="fake",
                stage="abstract",
                screened_at=datetime.now(UTC),
                escalated=bool(i % 2),
            )
            for i, a in enumerate(articles)
        ]
        return StrategyRun(out, [])

    strategy = MagicMock()
    strategy.screen = fake_screen
    screener = MagicMock()
    screener.calls = 1
    from tasks import benchmark as task

    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("litprism.screen.strategies.get_strategy", return_value=strategy),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)
    await db.refresh(run)
    assert run.status == "completed", run.error
    assert run.escalated == 75 and run.model_used == "cheap"


async def test_compare_separates_escalation_models_and_reports_share(client, db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    with_abstract = await db.scalar(
        select(func.count())
        .select_from(BenchmarkRecord)
        .where(BenchmarkRecord.dataset_id == ds.id, BenchmarkRecord.abstract.is_not(None))
    )

    def mk(strategy, esc, n, when):
        return BenchmarkRun(
            dataset_id=ds.id,
            status="completed",
            strategy=strategy,
            model_used="m1",
            escalation_model=esc,
            escalated=n,
            metrics={"recall": 0.9, "work_saved": 0.5},
            completed_at=datetime(2026, 12, when, tzinfo=UTC),
        )

    db.add_all(
        [mk("baseline", None, None, 1), mk("escalate", "s1", 10, 2), mk("escalate", "s2", 20, 3)]
    )
    await db.commit()
    rows = (await client.get("/benchmarks/compare")).json()
    esc = {r["escalation_model"]: r for r in rows if r["strategy"] == "escalate"}
    assert set(esc) == {"s1", "s2"} and esc["s1"]["escalated"] == 10
    assert esc["s2"]["escalated_share"] == round(20 / with_abstract, 4)
    base = next(r for r in rows if r["strategy"] == "baseline")
    assert base["escalated"] is None and base["escalated_share"] is None


async def _make_run(db, **kw):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(dataset_id=ds.id, total=110, **kw)
    db.add(run)
    await db.commit()
    return run


async def test_slow_run_with_recent_progress_is_not_expired(db):
    from datetime import timedelta

    from api.benchmarks import _expire_stale

    now = datetime.now(UTC)
    slow = await _make_run(
        db,
        status="running",
        created_at=now - timedelta(minutes=45),
        progress_at=now - timedelta(minutes=2),
    )
    stuck = await _make_run(
        db,
        status="running",
        created_at=now - timedelta(minutes=45),
        progress_at=now - timedelta(minutes=31),
    )
    never = await _make_run(db, status="pending", created_at=now - timedelta(minutes=31))
    batch = await _make_run(db, status="running", mode="batch", created_at=now - timedelta(hours=5))
    paused = await _make_run(db, status="paused", created_at=now - timedelta(hours=5))
    await _expire_stale(db)
    for r in (slow, stuck, never, batch, paused):
        await db.refresh(r)
    assert slow.status == "running"
    assert (stuck.status, stuck.error) == ("failed", "Timed out")
    assert never.status == "failed"
    assert batch.status == "running" and paused.status == "paused"


async def test_task_writes_progress_at_throttled_and_stops_when_failed(db):
    run = await _make_run(db, status="pending")

    async def fake_batch(articles, criteria, stage):
        return [], []

    screener = MagicMock()
    screener.calls = 0
    screener.ascreen_batch = fake_batch
    from tasks import benchmark as task

    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)
        await db.refresh(run)
        started = run.progress_at
        assert started is not None  # written when the run starts
        # Chunks finish within 10 s, so the throttle keeps the first value.
        assert run.status != "pending"

        # Throttle off: every chunk moves progress_at.
        run.status, run.progress_at = "pending", None
        await db.commit()
        with patch.object(task, "PROGRESS_WRITE_EVERY", -1):
            await task._run(run.id)
        await db.refresh(run)
        assert run.progress_at is not None and run.progress_at >= started

    # A run marked failed meanwhile makes the task stop without overwriting it.
    run.status, run.error, run.processed = "pending", None, 0

    async def mark_failed(articles, criteria, stage):
        run.status, run.error = "failed", "Timed out"
        await db.commit()
        return [], []

    screener.ascreen_batch = mark_failed
    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)
    await db.refresh(run)
    assert run.status == "failed" and run.error == "Timed out"


async def test_start_with_repeats_multiplies_the_estimate(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    with patch("api.benchmarks.run_benchmark.delay"):
        one = (await client.post(f"/benchmarks/{slug}/run")).json()
        run = await db.get(BenchmarkRun, one["id"])
        run.status = "failed"
        await db.commit()
        three = await client.post(f"/benchmarks/{slug}/run", json={"repeats": 3})
    assert three.status_code == 202, three.text
    body = three.json()
    assert body["repeats"] == 3 and body["total"] == 3 * one["total"]
    assert body["estimated_calls"] == 3 * one["estimated_calls"]


async def test_repeats_must_be_1_to_5_and_not_batch(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    assert (await client.post(f"/benchmarks/{slug}/run", json={"repeats": 6})).status_code == 422
    assert (await client.post(f"/benchmarks/{slug}/run", json={"repeats": 0})).status_code == 422
    resp = await client.post(f"/benchmarks/{slug}/run", json={"mode": "batch", "repeats": 2})
    assert resp.status_code == 422


async def test_task_repeats_the_dataset_and_reports_mean_min_max(db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(dataset_id=ds.id, status="pending", total=ds.record_count * 3, repeats=3)
    db.add(run)
    await db.commit()
    seen = {"calls": 0}
    per_pass = ds.record_count // 10  # chunks of 10 records

    async def fake_batch(articles, criteria, stage):
        # Pass 0 and 2 keep everything; pass 1 excludes everything.
        keep = (seen["calls"] // per_pass) != 1
        seen["calls"] += 1
        out = [
            ScreeningResult(
                article_id=a.id,
                decision="include" if keep else "exclude",
                confidence=0.9,
                reasoning="x",
                criteria_hits=[],
                model_used="fake-model",
                llm_provider="fake",
                stage="abstract",
                screened_at=datetime.now(UTC),
            )
            for a in articles
        ]
        return out, []

    screener = MagicMock()
    screener.calls = 450
    screener.ascreen_batch = fake_batch
    from tasks import benchmark as task

    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)

    await db.refresh(run)
    assert run.status == "completed", run.error
    assert run.processed == run.total == 450
    assert [m["recall"] for m in run.repeat_metrics] == [1.0, 0.0, 1.0]
    m = run.metrics
    assert m["recall"] == round(2 / 3, 4) and m["recall_min"] == 0.0 and m["recall_max"] == 1.0
    assert m["passes"] == 3
    # Every relevant record was missed in exactly one of three passes.
    assert len(m["unstable_records"]) == ds.relevant_count
    assert {u["missed_in"] for u in m["unstable_records"]} == {1}


async def test_compare_row_carries_repeats(client, db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    db.add(
        BenchmarkRun(
            dataset_id=ds.id,
            status="completed",
            model_used="m1",
            repeats=3,
            metrics={"recall": 0.8, "recall_min": 0.7, "recall_max": 0.85},
            completed_at=datetime(2026, 12, 2, tzinfo=UTC),
        )
    )
    await db.commit()
    row = (await client.get("/benchmarks/compare")).json()[0]
    assert row["repeats"] == 3 and row["metrics"]["recall_min"] == 0.7


# --- Reworded criteria (variants) -----------------------------------------------------------

_VARIANT = {"inclusion": ["Reworded inclusion"], "exclusion": ["Reworded exclusion"]}


async def _slug(db) -> str:
    await seed_datasets(db)
    return (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one().slug


async def _start(client, slug, **body):
    with patch("api.benchmarks.run_benchmark.delay"):
        return await client.post(f"/benchmarks/{slug}/run", json=body)


async def test_run_with_a_variant_stores_wording_and_label(client, db):
    slug = await _slug(db)
    resp = await _start(client, slug, criteria=_VARIANT, criteria_label="  My wording ")
    assert resp.status_code == 202, resp.text
    assert resp.json()["criteria"] == _VARIANT and resp.json()["criteria_label"] == "My wording"


async def test_variant_label_defaults(client, db):
    slug = await _slug(db)
    resp = await _start(client, slug, criteria=_VARIANT)
    assert resp.json()["criteria_label"] == "Reworded criteria"


async def test_run_without_a_variant_has_no_wording(client, db):
    slug = await _slug(db)
    resp = await _start(client, slug, criteria_label="ignored")
    assert resp.json()["criteria"] is None and resp.json()["criteria_label"] is None


async def test_variant_equal_to_published_is_stored_as_null(client, db):
    slug = await _slug(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    same = {
        "inclusion": [f"  {i} " for i in ds.criteria["inclusion"]],
        "exclusion": list(ds.criteria.get("exclusion", [])),
    }
    resp = await _start(client, slug, criteria=same, criteria_label="Same")
    assert resp.status_code == 202, resp.text
    assert resp.json()["criteria"] is None and resp.json()["criteria_label"] is None


async def test_variant_validation(client, db):
    slug = await _slug(db)
    bad = [
        {"inclusion": [], "exclusion": []},
        {"inclusion": ["   "], "exclusion": []},
        {"inclusion": ["x" * 1001], "exclusion": []},
        {"inclusion": ["ok"] * 31, "exclusion": []},
        {"inclusion": ["ok"], "exclusion": ["ok"] * 31},
    ]
    for criteria in bad:
        resp = await client.post(f"/benchmarks/{slug}/run", json={"criteria": criteria})
        assert resp.status_code == 422, criteria
    too_long = await client.post(
        f"/benchmarks/{slug}/run", json={"criteria": _VARIANT, "criteria_label": "x" * 81}
    )
    assert too_long.status_code == 422


def _ok_screener(seen: list):
    async def fake_batch(articles, criteria, stage):
        seen.append(criteria)
        return [
            ScreeningResult(
                article_id=a.id,
                decision="include",
                confidence=0.9,
                reasoning="x",
                criteria_hits=[],
                model_used="fake-model",
                llm_provider="fake",
                stage="abstract",
                screened_at=datetime.now(UTC),
            )
            for a in articles
        ], []

    screener = MagicMock()
    screener.calls = 1
    screener.ascreen_batch = fake_batch
    return screener


async def _run_task(db, **run_kw):
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(dataset_id=ds.id, status="pending", total=ds.record_count, **run_kw)
    db.add(run)
    await db.commit()
    seen: list = []
    from tasks import benchmark as task

    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=_ok_screener(seen)),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await task._run(run.id)
    await db.refresh(run)
    assert run.status == "completed", run.error
    return ds, seen


async def test_live_task_screens_with_the_variant_wording(db):
    await seed_datasets(db)
    _, seen = await _run_task(db, criteria=_VARIANT, criteria_label="v", repeats=2)
    assert seen and all(
        c.inclusion == _VARIANT["inclusion"] and c.exclusion == _VARIANT["exclusion"] for c in seen
    )


async def test_live_task_without_a_variant_uses_published_wording(db):
    await seed_datasets(db)
    ds, seen = await _run_task(db)
    assert seen and all(c.inclusion == ds.criteria["inclusion"] for c in seen)


async def test_batch_plan_uses_the_variant_wording(db):
    from tasks.batch import _benchmark_plan

    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    records = list(
        (await db.execute(select(BenchmarkRecord).where(BenchmarkRecord.dataset_id == ds.id)))
        .scalars()
        .all()
    )
    variant = BenchmarkRun(dataset_id=ds.id, strategy="baseline", criteria=_VARIANT)
    plain = BenchmarkRun(dataset_id=ds.id, strategy="baseline")
    assert _benchmark_plan(variant, ds, records)[1].inclusion == _VARIANT["inclusion"]
    assert _benchmark_plan(plain, ds, records)[1].inclusion == ds.criteria["inclusion"]


async def test_compare_gives_published_and_each_variant_their_own_row(client, db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()

    def mk(label, recall, day):
        return BenchmarkRun(
            dataset_id=ds.id,
            status="completed",
            strategy="baseline",
            model_used="m1",
            metrics={"recall": recall},
            criteria=_VARIANT if label else None,
            criteria_label=label,
            completed_at=datetime(2026, 12, day, tzinfo=UTC),
        )

    db.add_all([mk(None, 0.8, 1), mk("A", 0.7, 2), mk("A", 0.9, 3), mk("B", 0.6, 4)])
    await db.commit()
    rows = (await client.get("/benchmarks/compare")).json()
    got = {r["criteria_label"]: r["metrics"]["recall"] for r in rows}
    assert got == {None: 0.8, "A": 0.9, "B": 0.6}
    variant = next(r for r in rows if r["criteria_label"] == "A")
    assert variant["criteria"] == _VARIANT
