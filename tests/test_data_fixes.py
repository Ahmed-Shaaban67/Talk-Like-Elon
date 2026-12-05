import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect_interviews as collector
import prepare_dataset as prepare


def test_unbold_known_speaker_is_a_new_turn():
    html = """<div class="entry-content">
    <p><strong>Elon Musk:</strong> First answer.</p>
    <p>Mathias Döpfner: A question?</p>
    <p><strong>Elon Musk:</strong> Next answer.</p>
    <p><strong>Mathias Döpfner:</strong> Earlier known label.</p>
    <p>Note: continuation text, not a known speaker.</p>
    </div>"""
    turns = collector.parse_post(html)["transcript"]
    assert [x["speaker_raw"] for x in turns] == ["Elon Musk", "Mathias Döpfner", "Elon Musk", "Mathias Döpfner"]
    assert turns[1]["text"] == "A question?"
    assert "Note: continuation text" in turns[3]["text"]


def test_embedded_known_speaker_is_excluded():
    doc = {"interview_id": "x", "group_id": "x",
           "speakers": [{"speaker": "Mathias Döpfner"}],
           "transcript": [{"role": "other", "text": "Question"},
                          {"role": "elon", "text": "Answer.\n\nMathias Döpfner: Another?"}]}
    assert prepare.extract_pairs(doc, clean=True, min_q=1, min_a=1, max_q=None, max_a=None) == []


def test_missing_raw_stops_before_dataset_can_be_written(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([{"status": "ok", "n_elon_turns": 5,
                                     "interview_id": "missing", "raw_path": str(tmp_path / "missing.json")}]))
    with pytest.raises(FileNotFoundError):
        prepare.build_dataset(sources_path=manifest, raw_dir=tmp_path)


def test_dataset_matches_frozen_groups():
    rows = json.loads((ROOT / "data/elon_qa.json").read_text(encoding="utf8"))
    mapping = json.loads((ROOT / "data/split_groups.json").read_text(encoding="utf8"))
    assert set(mapping) == {r["group_id"] for r in rows}
    assert all(r["split"] == mapping[r["group_id"]] for r in rows)
    assert len({r["group_id"] for r in rows if r["split"] == "test"}) >= 3
