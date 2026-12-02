# Handoff — M1 (data collection) → M2 (data engineering)

Schema and rules: [`DATA_CONTRACT.md`](DATA_CONTRACT.md) (working contract v1). This page is the practical "how do I get and use the data".

## 1. Get the data (≈ 3 minutes for the full set)

Raw transcripts are **not in Git** (redistribution rights unclear). Regenerate them from the repository root:

```bash
git switch main && git pull                      # once M1's PR is merged
python -m venv .venv && source .venv/bin/activate # Windows: .venv\Scripts\activate
pip install -r scripts/requirements-collect.txt
python -m pytest tests/test_collect_interviews.py -q   # offline tests, no network
python scripts/collect_interviews.py --sample     # early sample: 3 interviews
python scripts/collect_interviews.py              # full set: all English posts
python scripts/validate_raw.py --labels --reference scripts/reference_2026-12-02.json
```

The collector reads `robots.txt` first and **stops without collecting anything** if it cannot read it (no HTTP 200).
It waits 2 s between requests: the full run is 1 + 6 + 57 = 64 requests, about 2–3 minutes.
It caches every page in `data/raw/_html/`; `--offline` re-parses the cache without touching the site.

| Exit code | `collect_interviews.py` | `validate_raw.py` |
|---|---|---|
| 0 | all requested posts processed, listing complete | no contract errors (warnings may remain) |
| 1 | at least one post `failed`, or the category listing was incomplete | contract errors found |
| 2 | stopped: robots.txt unreadable or category not listable | — |

## 2. What you receive

| Path | Content | In Git? |
|---|---|---|
| `data/sources.json` | one entry per English post: IDs, group, URL, status, counts, hash | yes |
| `data/raw/<interview_id>.json` | structured transcript (`preamble` + speaker `transcript` turns) | no |
| `data/raw/_html/`, `data/raw/collect.log` | page cache and run log | no |

Read a raw file:

```python
import json, pathlib
for e in json.loads(pathlib.Path("data/sources.json").read_text(encoding="utf-8")):
    if e["status"] != "ok" or e["superseded_by"]:
        continue                                      # failed / duplicate / already inside an all-in-one post
    doc = json.loads(pathlib.Path(e["raw_path"]).read_text(encoding="utf-8"))
    for prev, cur in zip(doc["transcript"], doc["transcript"][1:]):
        if prev["role"] == "other" and cur["role"] == "elon":
            question, answer = prev["text"], cur["text"]   # your cleaning/filtering goes here
```

## 3. Rules M2 must apply

1. **Skip posts with `superseded_by`** — their text is already in the all-in-one post (15 posts, 96–99 % identical paragraphs measured).
2. **Split by `group_id`**, never by row or post (12 multi-post groups + standalone posts).
3. **Answers only from `role == "elon"`**, questions only from `role == "other"`; skip `unknown`.
4. Text is the original wording: timestamps `(15:00)`, stage directions `(laughs)`, typos are still there. Removing them is your decision — please record it in `DATA_CONTRACT.md` §4.
5. `published_date` is when the post was published, **not** when the interview took place.

## 4. Expected values (independent reference)

`scripts/reference_2026-12-02.json` holds, for **all 57 posts**, the turn counts and `content_hash` computed on 2026-12-02 by an
**independent JavaScript re-implementation** of the parsing rules, run in a browser on the live pages (IDs, counts and hashes only — no transcript text).
`validate_raw.py --reference …` compares your Python run with it post by post. A full match means the two implementations agree character for character.
A mismatch is a warning, not an error: the site owner may have edited a post since.

Early sample:

| interview_id | turns | Elon turns | paragraphs | content_hash (first 16 hex) |
|---|---|---|---|---|
| `emi_20210216_1-on-1-with-sandy-munro-english` | 92 | 46 | 121 | `09f36195f2d40796` |
| `emi_20210421_the-joe-rogan-experience-1169-elon-musk-the-full-interview` | 1291 | 631 | 1335 | `c59152db7b4ad21d` |
| `emi_20220118_lex-fridman-ai-podcast-iii-part-1` | 76 | 38 | 87 | `2bc7e7749307097a` |

Full set, according to the reference (to be confirmed by the Python run):

| | posts | turns | Elon turns |
|---|---|---|---|
| all English posts | 57 | 7,608 | 3,643 |
| usable (not superseded) | 42 in 29 groups | 5,250 | 2,495 |

These are speaker *turns*, not Q&A pairs — the number of usable pairs is M2's result.

## 5. Known characteristics (not bugs)

- **Speaker spelling variants are kept**: e.g. `Jaime` (10 turns) and `Jamie` (5) in Rogan #1169. Both are `role: other`.
- **Elon's label varies**: `Elon Musk`, `Elon` (137 turns, e.g. all of Third Row Tesla), `Eon Musk` (a typo on the site, 1 turn) and `Elon Musk (voice-over)` (3 turns) all map to `speaker: "Elon Musk"`, `role: elon`. `speaker_raw` keeps the original.
- **Expected validator warning**: `emi_20210929_tesla-ai-day-the-presentation-ii` has **no Elon turns** (only Tesla engineers speak). Four more usable posts have fewer than 5 Elon turns (Neuralink presentation, Model S Plaid event, AI Day presentation I, World Internet Conference).
- **Presentations** (Battery Day, AI Day, Master Plan 3, Neuralink) have few interviewer questions and several speakers (`Drew Baglino`, `A speaker from the audience`, `Moderator`…). Filter with `n_turns` / `n_elon_turns` or by `group_id` — open item for M2 + M4.
- **Pull quotes** (`<blockquote>`: Ron Baron I and II, Sam Altman interview) are excluded because they repeat transcript lines; their count is in `n_blockquotes_excluded`.
- **Preamble** = the site author's intro, never speech.
- Tell M1 if the validator warns that a `superseded_overlap` is below 0.90, or that a part's all-in-one post is not `ok` (the part's text would then be lost by skipping it).

## 6. Acceptance (M2 fills in)

- [ ] Sample regenerated, `validate_raw.py` PASS, reference shows 3/3 match — M2 name/date: ____
- [ ] Q&A extraction runs on the sample with no manual fixes — ____
- [ ] Full set accepted — commit: ____
