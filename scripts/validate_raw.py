#!/usr/bin/env python3
"""Validate M1's output against docs/DATA_CONTRACT.md (§1–§3).

Usage (from the repository root):
    python scripts/validate_raw.py            # check data/sources.json and data/raw/*.json
    python scripts/validate_raw.py --labels   # also list every speaker label for manual review
    python scripts/validate_raw.py --reference scripts/reference_2026-12-02.json
                                              # compare counts/hashes with an independent reference parse

Exit code 0 = no errors (warnings may still be printed), 1 = contract violations found.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect_interviews import (  # noqa: E402  (reuse the collector's rules, so both agree)
    MANIFEST_PATH, ROOT, SOURCE_WEBSITE, classify_speaker, content_hash, interview_id_from_url,
)

MANIFEST_FIELDS = {
    "interview_id", "group_id", "part", "superseded_by", "superseded_overlap", "title", "published_date",
    "source_url", "source_website", "language", "speakers", "n_turns", "n_elon_turns", "n_paragraphs",
    "n_blockquotes_excluded", "content_hash", "status", "error", "duplicate_of", "retrieved_at", "raw_path",
}
RAW_FIELDS = {
    "interview_id", "group_id", "part", "title", "published_date", "source_url", "source_website",
    "language", "retrieved_at", "content_hash", "speakers", "preamble", "transcript",
}
TURN_FIELDS = {"turn", "speaker_raw", "speaker", "role", "text"}
STATUSES = {"ok", "failed", "no_transcript", "duplicate"}
ROLES = {"elon", "other", "unknown"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def err(self, where, msg):
        self.errors.append(f"ERROR   {where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"WARNING {where}: {msg}")


def check_manifest(entries: list, rep: Report) -> dict:
    by_id = {}
    if not isinstance(entries, list):
        rep.err("sources.json", "must be a JSON array")
        return by_id
    ids = [e.get("interview_id") for e in entries]
    if ids != sorted(ids):
        rep.err("sources.json", "entries must be sorted by interview_id")
    for e in entries:
        iid = e.get("interview_id", "?")
        if iid in by_id:
            rep.err(iid, "duplicate interview_id in manifest")
        by_id[iid] = e
        if set(e) != MANIFEST_FIELDS:
            rep.err(iid, f"fields differ from contract: missing {sorted(MANIFEST_FIELDS - set(e))}, extra {sorted(set(e) - MANIFEST_FIELDS)}")
            continue
        try:
            if interview_id_from_url(e["source_url"]) != iid:
                rep.err(iid, "interview_id is not derived from source_url")
        except ValueError as exc:
            rep.err(iid, str(exc))
        if e["status"] not in STATUSES:
            rep.err(iid, f"bad status {e['status']!r}")
        if e["source_website"] != SOURCE_WEBSITE or e["language"] != "en":
            rep.err(iid, "source_website/language wrong")
        if not DATE_RE.match(e["published_date"] or "") or e["published_date"].replace("-", "") != iid[4:12]:
            rep.err(iid, "published_date must match the date in the ID/URL")
        if not TS_RE.match(e["retrieved_at"] or ""):
            rep.err(iid, "retrieved_at must be YYYY-MM-DDTHH:MM:SSZ")
        if e["status"] == "ok":
            if e["raw_path"] != f"data/raw/{iid}.json":
                rep.err(iid, "ok entry must have raw_path data/raw/<id>.json")
            if not (e["content_hash"] or "").startswith("sha256:"):
                rep.err(iid, "ok entry needs content_hash")
            if e["n_turns"] <= 0:
                rep.err(iid, "ok entry with no turns")
            if e["n_elon_turns"] == 0:
                rep.warn(iid, "no Elon Musk turns — check speaker labels")
        else:
            if e["raw_path"] is not None:
                rep.err(iid, f"{e['status']} entry must have raw_path null")
            if e["status"] in ("failed", "no_transcript") and not e["error"]:
                rep.err(iid, f"{e['status']} entry must explain the error")
        if e["status"] == "duplicate" and e["duplicate_of"] not in by_id and e["duplicate_of"] not in ids:
            rep.err(iid, "duplicate_of must name another manifest entry")
    # cross-entry checks
    for iid, e in by_id.items():
        if e.get("status") == "duplicate" and by_id.get(e.get("duplicate_of"), {}).get("status") != "ok":
            rep.warn(iid, f"duplicate_of {e.get('duplicate_of')} is not an ok entry — re-run the full collection")
        sup = e.get("superseded_by")
        if sup:
            if sup not in by_id:
                rep.warn(iid, f"superseded_by {sup} not in manifest (subset run?)")
            elif by_id[sup]["group_id"] != e["group_id"]:
                rep.err(iid, "superseded_by points outside its group")
            elif by_id[sup]["status"] != "ok" and e["status"] == "ok":
                rep.warn(iid, f"its all-in-one post {sup} is '{by_id[sup]['status']}' — this part's text would be lost if M2 skips it")
            ov = e.get("superseded_overlap")
            if ov is not None and ov < 0.9:
                rep.warn(iid, f"only {ov:.0%} of paragraphs found in {sup} — review the SUPERSEDED mapping")
    groups = Counter(e["group_id"] for e in by_id.values() if "group_id" in e)
    for iid, e in by_id.items():
        if e.get("part") is not None and groups[e["group_id"]] < 2:
            rep.warn(iid, "has a part number but its group has only one post in this manifest")
    hashes = Counter(e["content_hash"] for e in by_id.values() if e.get("status") == "ok")
    for h, n in hashes.items():
        if n > 1:
            rep.err("sources.json", f"{n} ok entries share content_hash {h[:19]}…")
    return by_id


def check_raw(iid: str, entry: dict, rep: Report, labels: Counter) -> None:
    path = ROOT / entry["raw_path"]
    if not path.exists():
        rep.err(iid, f"raw file missing: {entry['raw_path']} (run scripts/collect_interviews.py)")
        return
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        rep.err(iid, f"raw file is not valid UTF-8 JSON: {exc}")
        return
    if set(raw) != RAW_FIELDS:
        rep.err(iid, f"raw fields differ: missing {sorted(RAW_FIELDS - set(raw))}, extra {sorted(set(raw) - RAW_FIELDS)}")
        return
    for k in ("interview_id", "group_id", "part", "title", "published_date", "source_url", "content_hash"):
        if raw[k] != entry[k]:
            rep.err(iid, f"raw.{k} differs from manifest")
    tr = raw["transcript"]
    for i, t in enumerate(tr):
        if set(t) != TURN_FIELDS:
            rep.err(iid, f"turn {i}: fields differ from contract")
            return
        if t["turn"] != i:
            rep.err(iid, f"turn numbering broken at {i}")
        if not isinstance(t["text"], str) or "\n\n\n" in t["text"]:
            rep.err(iid, f"turn {i}: text must be a string; paragraphs joined by exactly one blank line")
        if t["role"] not in ROLES:
            rep.err(iid, f"turn {i}: bad role {t['role']!r}")
        if (t["speaker"], t["role"]) != classify_speaker(t["speaker_raw"]):
            rep.err(iid, f"turn {i}: speaker/role inconsistent with speaker_raw {t['speaker_raw']!r}")
        if t["text"] != t["text"].strip() or " " in t["text"]:
            rep.err(iid, f"turn {i}: whitespace not normalized")
        if not t["text"]:
            rep.warn(iid, f"turn {i}: empty text after label {t['speaker_raw']!r}")
        labels[(t["speaker_raw"], t["role"])] += 1
        if t["role"] != "elon" and re.search(r"elon|musk", t["speaker_raw"], re.IGNORECASE):
            rep.warn(iid, f"turn {i}: label {t['speaker_raw']!r} mentions Elon/Musk but is not role 'elon' — check ELON_ALIASES")
    if content_hash(tr) != raw["content_hash"]:
        rep.err(iid, "content_hash does not match transcript (file edited by hand?)")
    if len(tr) != entry["n_turns"] or sum(t["role"] == "elon" for t in tr) != entry["n_elon_turns"]:
        rep.err(iid, "turn counts differ from manifest")
    if sorted(s["speaker"] for s in raw["speakers"]) != entry["speakers"]:
        rep.err(iid, "speakers list differs from manifest")


def compare_reference(by_id: dict, reference: dict, rep: Report) -> None:
    """Compare ok entries with an independent reference parse (made in a browser on the live site).

    Differences are warnings, not errors: the site owner may have edited a post since the reference date.
    """
    keys = ("n_turns", "n_elon_turns", "n_paragraphs", "content_hash")
    match = compared = 0
    not_collected = [i for i in reference["interviews"] if i not in by_id]
    for iid, exp in sorted(reference["interviews"].items()):
        e = by_id.get(iid)
        if e is None:
            continue                                        # not collected in this manifest (e.g. --sample)
        if e.get("status") != "ok":
            rep.warn(iid, f"ok in the reference but status here is {e.get('status')}")
            continue
        compared += 1
        diff = [k for k in keys if e.get(k) != exp.get(k)]
        if diff:
            rep.warn(iid, "differs from reference: " + ", ".join(f"{k} {e.get(k)} vs {exp.get(k)}" for k in diff))
        else:
            match += 1
    print(f"reference ({reference.get('created')}): {match}/{compared} ok posts match exactly "
          f"({len(reference['interviews'])} posts in reference, {len(not_collected)} not in this manifest)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", action="store_true", help="print every speaker label with its role and count")
    ap.add_argument("--reference", type=Path, help="JSON file of expected counts/hashes per interview_id")
    args = ap.parse_args(argv)
    rep = Report()
    if not MANIFEST_PATH.exists():
        print("data/sources.json not found — run scripts/collect_interviews.py first")
        return 1
    try:
        entries = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"data/sources.json is not valid JSON: {exc}")
        return 1
    by_id = check_manifest(entries, rep)
    labels: Counter = Counter()
    for iid, e in by_id.items():
        if e.get("status") == "ok" and set(e) == MANIFEST_FIELDS:
            check_raw(iid, e, rep, labels)
    raw_files = {p.stem for p in (ROOT / "data" / "raw").glob("*.json")}
    for stray in sorted(raw_files - {i for i, e in by_id.items() if e.get("status") == "ok"}):
        rep.warn(stray, "raw file has no ok manifest entry (left over from an older run?)")

    status = Counter(e.get("status") for e in by_id.values())
    ok = [e for e in by_id.values() if e.get("status") == "ok"]
    usable = [e for e in ok if not e.get("superseded_by")]
    print(f"manifest entries: {len(by_id)} | status: {dict(status)}")
    print(f"ok posts: {len(ok)} | usable (not superseded): {len(usable)} | groups among usable: {len({e['group_id'] for e in usable})}")
    print(f"turns in usable posts: {sum(e['n_turns'] for e in usable)} | Elon turns: {sum(e['n_elon_turns'] for e in usable)}")
    if args.labels:
        print("\nspeaker labels (label | role | turns):")
        for (lab, role), n in sorted(labels.items(), key=lambda x: (-x[1], x[0])):
            print(f"  {lab!r:45} {role:8} {n}")
    if args.reference:
        compare_reference(by_id, json.loads(args.reference.read_text(encoding="utf-8")), rep)
    for line in rep.warnings + rep.errors:
        print(line)
    print(f"\n{'PASS' if not rep.errors else 'FAIL'}: {len(rep.errors)} errors, {len(rep.warnings)} warnings")
    return 0 if not rep.errors else 1


if __name__ == "__main__":
    sys.exit(main())
