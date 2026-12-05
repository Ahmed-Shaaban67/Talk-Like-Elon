#!/usr/bin/env python3
"""M2 — build data/elon_qa.json from data/raw/*.json + data/sources.json.

Rules (docs/DATA_CONTRACT.md §4, docs/HANDOFF_M1_M2.md §3):
  - Skip posts with superseded_by != null
  - Skip status != ok
  - Questions from role == "other", answers from role == "elon"
  - Split by group_id (seed 42), ≈ 80 / 10 / 10
  - Optional text cleaning + length filters (recorded below)

Run from repo root:
  python scripts/prepare_dataset.py
  python scripts/prepare_dataset.py --min-q 10 --min-a 20 --max-a 2000
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "sources.json"
RAW_DIR = ROOT / "data" / "raw"
OUT_PATH = ROOT / "data" / "elon_qa.json"
PROCESSED_DIR = ROOT / "data" / "processed"
SPLIT_PATH = ROOT / "data" / "split_groups.json"

SPLIT_SEED = 42
TRAIN_RATIO = 0.80
VAL_RATIO = 0.10
# remainder → test

# Text cleaning decisions (also document in DATA_CONTRACT.md §4 when freezing):
# - strip leading timestamps like (15:00) / [12:34]
# - strip stage directions like (laughs), [unintelligible]
# - collapse whitespace
TIMESTAMP_RE = re.compile(r"^\s*[\[(]\d{1,2}:\d{2}(?::\d{2})?[\])]\s*")
STAGE_DIR_RE = re.compile(
    r"[\[(](?:laughs?|laughter|applause|crosstalk|inaudible|unintelligible|"
    r"music|cheers|pause|silence|coughs?|sighs?)[\])]",
    re.IGNORECASE,
)
WS_RE = re.compile(r"[ \t\u00a0]+")


def clean_text(text: str) -> str:
    text = TIMESTAMP_RE.sub("", text)
    text = STAGE_DIR_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paras = []
    for para in text.split("\n"):
        para = WS_RE.sub(" ", para).strip()
        if para:
            paras.append(para)
    return "\n\n".join(paras)


def load_sources(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def usable_entries(manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for e in manifest:
        if e.get("status") != "ok":
            continue
        if e.get("superseded_by"):
            continue
        out.append(e)
    return out


def extract_pairs(
    doc: dict[str, Any],
    *,
    clean: bool,
    min_q: int,
    min_a: int,
    max_q: int | None,
    max_a: int | None,
) -> list[dict[str, str]]:
    """Adjacent other→elon turns become one Q&A pair."""
    transcript = doc.get("transcript") or []
    pairs: list[dict[str, str]] = []
    q_idx = 0
    names = [s.get("speaker", "") for s in doc.get("speakers", []) if s.get("speaker")]
    label_re = re.compile(r"(?:^|\n)\s*(?:" + "|".join(re.escape(n) for n in sorted(set(names), key=len, reverse=True)) + r")\s*:", re.IGNORECASE) if names else None
    for prev, cur in zip(transcript, transcript[1:]):
        if prev.get("role") != "other" or cur.get("role") != "elon":
            continue
        q = clean_text(prev["text"]) if clean else prev["text"].strip()
        a = clean_text(cur["text"]) if clean else cur["text"].strip()
        if not q or not a:
            continue
        if len(q) < min_q or len(a) < min_a:
            continue
        if max_q is not None and len(q) > max_q:
            continue
        if max_a is not None and len(a) > max_a:
            continue
        if label_re and (label_re.search(q) or label_re.search(a)):
            q_idx += 1
            continue
        pairs.append(
            {
                "id": f"{doc['interview_id']}_q{q_idx:03d}",
                "question": q,
                "answer": a,
                "interview_id": doc["interview_id"],
                "group_id": doc["group_id"],
            }
        )
        q_idx += 1
    return pairs


def assign_splits(
    group_ids: list[str],
    *,
    seed: int = SPLIT_SEED,
    train_ratio: float = TRAIN_RATIO,
    val_ratio: float = VAL_RATIO,
) -> dict[str, str]:
    """Map each group_id → train|validation|test. Deterministic with seed."""
    ids = sorted(set(group_ids))
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(ids))
    n = len(ids)
    n_train = max(1, int(round(n * train_ratio))) if n >= 3 else max(1, n - 2)
    n_val = max(1, int(round(n * val_ratio))) if n >= 3 else (1 if n >= 2 else 0)
    if n_train + n_val >= n and n >= 3:
        n_val = max(1, n - n_train - 1)
    n_test = n - n_train - n_val
    if n >= 3 and n_test < 1:
        n_train = n - 2
        n_val = 1
        n_test = 1

    mapping: dict[str, str] = {}
    for i, idx in enumerate(order):
        gid = ids[int(idx)]
        if i < n_train:
            mapping[gid] = "train"
        elif i < n_train + n_val:
            mapping[gid] = "validation"
        else:
            mapping[gid] = "test"
    return mapping


def build_dataset(
    *,
    sources_path: Path = SOURCES,
    raw_dir: Path = RAW_DIR,
    clean: bool = True,
    min_q: int = 8,
    min_a: int = 15,
    max_q: int | None = 1500,
    max_a: int | None = 2500,
    min_elon_turns: int = 5,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    manifest = load_sources(sources_path)
    usable = usable_entries(manifest)

    rows: list[dict[str, Any]] = []
    skipped_low_elon = 0
    missing_raw = 0

    for e in usable:
        if int(e.get("n_elon_turns") or 0) < min_elon_turns:
            skipped_low_elon += 1
            continue
        raw_path = Path(e["raw_path"]) if e.get("raw_path") else raw_dir / f"{e['interview_id']}.json"
        if not raw_path.is_absolute():
            raw_path = ROOT / raw_path
        if not raw_path.exists():
            missing_raw += 1
            print(f"WARN: missing raw file: {raw_path}", file=sys.stderr)
            continue
        doc = json.loads(raw_path.read_text(encoding="utf-8"))
        pairs = extract_pairs(
            doc,
            clean=clean,
            min_q=min_q,
            min_a=min_a,
            max_q=max_q,
            max_a=max_a,
        )
        rows.extend(pairs)

    if missing_raw:
        raise FileNotFoundError(
            f"{missing_raw} required raw transcripts missing under {raw_dir}. "
            "Run: python scripts/collect_interviews.py"
        )

    if not rows:
        raise ValueError("No usable Q&A pairs produced; check inputs and filters.")
    split_map = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    groups = {r["group_id"] for r in rows}
    if groups != set(split_map) or not set(split_map.values()) <= {"train", "validation", "test"}:
        raise ValueError("Dataset groups do not match the frozen split mapping; review data/split_groups.json.")
    for r in rows:
        r["split"] = split_map[r["group_id"]]

    stats = {
        "n_manifest": len(manifest),
        "n_usable_posts": len(usable),
        "n_skipped_low_elon": skipped_low_elon,
        "n_missing_raw": missing_raw,
        "n_pairs": len(rows),
        "n_groups": len(split_map),
        "split_counts": {
            s: sum(1 for r in rows if r["split"] == s)
            for s in ("train", "validation", "test")
        },
        "group_split": split_map,
        "filters": {
            "clean": clean,
            "min_q": min_q,
            "min_a": min_a,
            "max_q": max_q,
            "max_a": max_a,
            "min_elon_turns": min_elon_turns,
            "split_mapping": str(SPLIT_PATH.relative_to(ROOT)),
        },
    }
    return rows, stats


def main() -> int:
    p = argparse.ArgumentParser(description="Build data/elon_qa.json (M2)")
    p.add_argument("--out", type=Path, default=OUT_PATH)
    p.add_argument("--no-clean", action="store_true", help="Keep original wording")
    p.add_argument("--min-q", type=int, default=8)
    p.add_argument("--min-a", type=int, default=15)
    p.add_argument("--max-q", type=int, default=1500)
    p.add_argument("--max-a", type=int, default=2500)
    p.add_argument(
        "--min-elon-turns",
        type=int,
        default=5,
        help="Skip interviews with fewer than N Elon turns (presentations)",
    )
    args = p.parse_args()

    rows, stats = build_dataset(
        clean=not args.no_clean,
        min_q=args.min_q,
        min_a=args.min_a,
        max_q=args.max_q,
        max_a=args.max_a,
        min_elon_turns=args.min_elon_turns,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    args.out.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    stats_path = PROCESSED_DIR / "prepare_stats.json"
    # group_split can be large; keep it for reproducibility
    stats_path.write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Wrote {len(rows)} pairs → {args.out}")
    print(f"Stats → {stats_path}")
    print(json.dumps({k: stats[k] for k in stats if k != "group_split"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

