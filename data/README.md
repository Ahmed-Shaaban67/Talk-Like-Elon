# data/

- `sources.json` — source manifest (M1). Committed; contains metadata and hashes, **no transcript text**. Schema: `docs/DATA_CONTRACT.md` §2.
- `raw/` — one JSON file per interview: `raw/<interview_id>.json` (M1). Git-ignored; regenerate with `python scripts/collect_interviews.py`. Schema: §3.
  - `raw/_html/` — page cache, `raw/collect.log` — run log (git-ignored).
- `processed/` — intermediate files (M2). Git-ignored.
- `elon_qa.json` — final dataset (M2). Schema in `docs/DATA_CONTRACT.md` §4.

How M2 gets and uses the raw data: `docs/HANDOFF_M1_M2.md`.
