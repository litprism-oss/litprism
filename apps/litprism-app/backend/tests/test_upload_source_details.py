import io
from datetime import date
from types import SimpleNamespace

import pytest
from docx import Document
from services.export import generate_prisma_s_docx
from services.source_hint import suggest_source

RIS = b"TY  - JOUR\nTI  - A study\nAB  - Abstract text.\nPY  - 2020\nDB  - Embase\nER  - \n"


@pytest.mark.parametrize(
    ("content", "filename", "ext", "expected"),
    [
        (RIS, "export.ris", ".ris", "Embase"),
        (b"TY  - JOUR\nTI  - x\nER  - \n", "scopus_2024.ris", ".ris", "Scopus"),
        (b"PMID- 1\n", "x.nbib", ".nbib", "PubMed"),
        (b"", "CINAHL results.csv", ".csv", "CINAHL"),
        (b"", "wos.bib", ".bib", "Web of Science"),
        (b"", "mystery.csv", ".csv", None),
    ],
)
def test_suggest_source(content, filename, ext, expected):
    assert suggest_source(content, filename, ext) == expected


async def test_upload_persists_details_and_patch(client, project_id):
    resp = await client.post(
        f"/projects/{project_id}/upload",
        files={"file": ("e.ris", io.BytesIO(RIS), "application/x-research-info-systems")},
        data={
            "source_label": "Embase",
            "platform": "Ovid",
            "date_searched": "2026-03-04",
            "search_strategy_used": "a AND b",
        },
    )
    assert resp.status_code == 201
    upload_id = resp.json()["upload_id"]
    row = (await client.get(f"/projects/{project_id}/uploads")).json()[0]
    assert row["platform"] == "Ovid"
    assert row["date_searched"] == "2026-03-04"

    patched = await client.patch(
        f"/projects/{project_id}/uploads/{upload_id}",
        json={"platform": "Elsevier", "date_searched": None},
    )
    assert patched.status_code == 200
    assert patched.json()["platform"] == "Elsevier"
    assert patched.json()["date_searched"] is None
    assert patched.json()["source_label"] == "Embase"

    missing = await client.patch(f"/projects/{project_id}/uploads/nope", json={})
    assert missing.status_code == 404

    events = (await client.get(f"/projects/{project_id}/activity")).json()
    kinds = [e["kind"] for e in events["items"]] if isinstance(events, dict) else []
    assert "upload.edited" in kinds


async def test_dry_run_suggests_source(client, project_id):
    resp = await client.post(
        f"/projects/{project_id}/upload?dry_run=true",
        files={"file": ("e.ris", io.BytesIO(RIS), "application/x-research-info-systems")},
    )
    assert resp.status_code == 200
    assert resp.json()["suggested_source"] == "Embase"


def _docx_text(upload) -> str:
    project = SimpleNamespace(name="Review")
    counts = {
        "db_records": 0,
        "other_records": 1,
        "duplicates_removed": 0,
        "records_screened": 1,
    }
    data = generate_prisma_s_docx(project, [], [upload], counts)
    return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)


def test_docx_upload_row_full_and_missing():
    base = {
        "filename": "e.ris",
        "record_count": 5,
        "limits_applied": None,
        "source_label": None,
        "platform": None,
        "date_searched": None,
        "search_strategy_used": None,
    }
    text = _docx_text(SimpleNamespace(**base))
    assert text.count("not recorded") >= 4

    full = {
        **base,
        "source_label": "Embase",
        "platform": "Ovid",
        "date_searched": date(2026, 3, 4),
        "search_strategy_used": "a AND b",
    }
    text = _docx_text(SimpleNamespace(**full))
    assert "Embase" in text and "Ovid" in text and "04 March 2026" in text
    assert "a AND b" in text and "not recorded" not in text
