"""Guess which database an uploaded export came from (pre-fills the upload form)."""

import re

_FILENAME_HINTS = [
    ("embase", "Embase"),
    ("scopus", "Scopus"),
    ("cinahl", "CINAHL"),
    ("wos", "Web of Science"),
    ("webofscience", "Web of Science"),
    ("web_of_science", "Web of Science"),
    ("pubmed", "PubMed"),
    ("medline", "MEDLINE"),
    ("psycinfo", "PsycINFO"),
    ("cochrane", "Cochrane Library"),
]

_DB_TAG_HINTS = [
    ("embase", "Embase"),
    ("scopus", "Scopus"),
    ("cinahl", "CINAHL"),
    ("web of science", "Web of Science"),
    ("clarivate", "Web of Science"),
    ("pubmed", "PubMed"),
    ("medline", "MEDLINE"),
    ("psycinfo", "PsycINFO"),
    ("cochrane", "Cochrane Library"),
]

_RIS_DB = re.compile(r"^(?:DB|DP|DS|N1)\s*-\s*(.+)$", re.MULTILINE | re.IGNORECASE)


def suggest_source(content: bytes, filename: str, ext: str) -> str | None:
    """Return a database name guessed from the file, or None."""
    if ext in (".nbib", ".txt"):
        return "PubMed"
    if ext == ".ris":
        text = content[:200_000].decode("utf-8", errors="ignore").lower()
        for m in _RIS_DB.finditer(text):
            value = m.group(1)
            for needle, name in _DB_TAG_HINTS:
                if needle in value:
                    return name
    name = re.sub(r"[\s\-]+", "", filename.lower())
    for needle, label in _FILENAME_HINTS:
        if needle in name or re.search(rf"(^|[^a-z]){needle}([^a-z]|$)", filename.lower()):
            return label
    return None
