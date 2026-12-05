"""M2 — contract checks for data/elon_qa.json (and prepare_dataset helpers)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from prepare_dataset import (  # noqa: E402
    assign_splits,
    clean_text,
    extract_pairs,
    usable_entries,
)

ELON_QA = ROOT / "data" / "elon_qa.json"
SOURCES = ROOT / "data" / "sources.json"


def test_clean_text_strips_timestamp_and_stage():
    assert clean_text("(15:00) Hello there (laughs)  world") == "Hello there world"


def test_usable_skips_superseded_and_failed():
    manifest = [
        {"status": "ok", "superseded_by": None, "interview_id": "a"},
        {"status": "ok", "superseded_by": "x", "interview_id": "b"},
        {"status": "failed", "superseded_by": None, "interview_id": "c"},
    ]
    got = usable_entries(manifest)
    assert [e["interview_id"] for e in got] == ["a"]


def test_extract_pairs_other_then_elon():
    doc = {
        "interview_id": "emi_test",
        "group_id": "emi_test",
        "transcript": [
            {"role": "other", "text": "What about Mars?"},
            {"role": "elon", "text": "We need to go."},
            {"role": "elon", "text": "And build a city."},
            {"role": "other", "text": "When?"},
            {"role": "unknown", "text": "both speak"},
            {"role": "elon", "text": "Soon."},
        ],
    }
    pairs = extract_pairs(doc, clean=False, min_q=1, min_a=1, max_q=None, max_a=None)
    assert len(pairs) == 1
    assert pairs[0]["question"] == "What about Mars?"
    assert pairs[0]["answer"] == "We need to go."
    assert pairs[0]["id"] == "emi_test_q000"


def test_assign_splits_by_group_deterministic():
    groups = [f"g{i}" for i in range(10)]
    a = assign_splits(groups, seed=42)
    b = assign_splits(groups, seed=42)
    assert a == b
    assert set(a.values()) <= {"train", "validation", "test"}
    assert "train" in a.values()
    # same group always same split
    assert len(a) == 10


@pytest.mark.skipif(not ELON_QA.exists(), reason="elon_qa.json not built yet")
def test_elon_qa_schema_and_split_integrity():
    rows = json.loads(ELON_QA.read_text(encoding="utf-8"))
    assert isinstance(rows, list) and rows

    required = {"id", "question", "answer", "interview_id", "group_id", "split"}
    ids = set()
    group_to_split: dict[str, str] = {}

    for r in rows:
        assert required <= set(r.keys())
        assert r["split"] in {"train", "validation", "test"}
        assert r["question"].strip()
        assert r["answer"].strip()
        assert r["id"] not in ids
        ids.add(r["id"])
        gid = r["group_id"]
        if gid in group_to_split:
            assert group_to_split[gid] == r["split"], f"group {gid} leaked across splits"
        else:
            group_to_split[gid] = r["split"]


@pytest.mark.skipif(not SOURCES.exists(), reason="sources.json missing")
def test_sources_manifest_present():
    manifest = json.loads(SOURCES.read_text(encoding="utf-8"))
    assert len(manifest) >= 1
    ok = [e for e in manifest if e.get("status") == "ok"]
    assert ok
