"""The 'complete' event always reaches the browser; the activity event is written once."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from db.models import ActivityEvent, ScreeningRun
from sqlalchemy import func, select
from tasks.screening import _maybe_complete_run, _record_finished


async def _running_run(db, project_id, criteria_id) -> ScreeningRun:
    run = ScreeningRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        criteria_id=criteria_id,
        stage="abstract",
        status="running",
        total_articles=0,
        screened_count=0,
        error_count=0,
        created_at=datetime.now(UTC),
    )
    db.add(run)
    await db.commit()
    return run


async def _finished_events(db, project_id) -> int:
    return await db.scalar(
        select(func.count()).where(
            ActivityEvent.project_id == project_id, ActivityEvent.kind == "screening.completed"
        )
    )


async def test_failing_activity_insert_still_publishes_complete(db, project_id, criteria_id):
    run = await _running_run(db, project_id, criteria_id)

    with (
        patch("services.events.publish_events") as publish,
        patch("services.activity.record", AsyncMock(side_effect=RuntimeError("db down"))),
    ):
        await _maybe_complete_run(run.id, project_id, criteria_id, "abstract", db)

    publish.assert_called_once()
    assert publish.call_args.args[0] == project_id
    await db.refresh(run)
    assert run.status == "completed"
    # The failed insert was rolled back: the session is still usable.
    assert await _finished_events(db, project_id) == 0


async def test_failing_activity_commit_rolls_back_the_session(db, project_id, criteria_id):
    run = await _running_run(db, project_id, criteria_id)
    real_commit = db.commit
    calls = {"n": 0}

    async def flaky_commit():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("commit failed")
        await real_commit()

    with patch("services.events.publish_events") as publish:
        db.commit = flaky_commit
        try:
            await _record_finished(db, run)
        finally:
            db.commit = real_commit

    # Still usable afterwards (the failed transaction was rolled back, not left pending).
    assert await _finished_events(db, project_id) == 0
    publish.assert_not_called()


async def test_two_completions_log_one_event(db, project_id, criteria_id):
    run = await _running_run(db, project_id, criteria_id)

    with patch("services.events.publish_events") as publish:
        await _maybe_complete_run(run.id, project_id, criteria_id, "abstract", db)
        await _maybe_complete_run(run.id, project_id, criteria_id, "abstract", db)
        await _record_finished(db, run)  # a re-dispatched task reaches it directly too

    assert await _finished_events(db, project_id) == 1
    assert publish.call_count == 1
