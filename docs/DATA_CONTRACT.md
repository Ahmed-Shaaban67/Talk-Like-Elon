# Data Contract — M1 · M2 · M3 · M4

Status: **WORKING CONTRACT v1** — approved by M1 (repo owner) on 2026-12-02 so work can proceed.
M2, M3 and M4 review it and request changes by PR; changes are announced in the team chat.

Changes from the first draft and why:

| Draft | Now | Why |
|---|---|---|
| `interview_001` (sequential) | `emi_<YYYYMMDD>_<post-slug>` | Sequential numbers depend on collection order; a re-run could renumber interviews and silently break M2's frozen split. A URL-derived ID is the same on every run. |
| no grouping | `group_id` + `part` | Some conversations are split over several posts (e.g. Lex Fridman III parts 1–5). Splitting by post would leak one conversation into train *and* test. |
| `date` | `published_date` | The only reliable date is the post's publication date in the URL. It is **not** the date the interview took place. |
| `speaker` only | `speaker_raw`, `speaker`, `role` | Keep the page's exact label for traceability; give M2 a clean field to filter on. |
| `status: ok/failed/skipped` | `ok / failed / no_transcript / duplicate` | Lets M2 and the report distinguish *why* an interview is missing. |

---

## 0. Source

- **Only** the English category of the assignment's site: `https://elon-musk-interviews.com`
  (redirects to `https://elonmuskinterviews.wordpress.com`), listing `/category/english/` and its `/page/N/` pages.
- German/Spanish posts and the alternative archive (`elonmuskarchive.org`) are **not** used unless the professor approves.
- Raw transcripts are **not committed** (redistribution rights unclear). They are regenerated with
  `python scripts/collect_interviews.py`. `data/sources.json` *is* committed and contains no transcript text.

## 1. Identifiers

| Field | Rule | Example |
|---|---|---|
| `interview_id` | `emi_` + date from the URL (`YYYYMMDD`) + `_` + the post slug from the URL, lowercase. Derived only from the URL, so it never changes between runs. | `emi_20210216_1-on-1-with-sandy-munro-english` |
| `group_id` | Same as `interview_id` for single-post interviews. For multi-part conversations, a shared ID `grp_<name>` taken from `GROUPS` in `scripts/collect_interviews.py` (a reviewed, hand-maintained mapping — not guessed at runtime). | `grp_lex-fridman-iii` |
| `part` | Part number within the group; `null` for single-post interviews and for an all-in-one post. | `2` |
| `superseded_by` | `interview_id` of an "all-in-one" post that already contains this post's transcript, else `null`. From `SUPERSEDED` in the collector; whenever a superseded post is collected, the collector measures its overlap with the all-in-one post (from this run or the existing raw file) and stores it in `superseded_overlap`. | `emi_20210421_the-joe-rogan-experience-1169-elon-musk-the-full-interview` |

**Every pair from one `group_id` must end up in the same split** (see §4).
**M2 must not build pairs from posts with `superseded_by != null`** — their text is already in the all-in-one post (measured 96–99 % of paragraphs identical on 2026-12-02), so using both would duplicate answers.

Groups found on 2026-12-02 (57 English posts):

| `group_id` | Posts | All-in-one post supersedes the parts? |
|---|---|---|
| `grp_rogan-1169` | parts I–V + full interview | yes |
| `grp_rogan-1470` | parts I–IV + full interview | yes |
| `grp_battery-day-2020` | parts I–IV + all-in-one | yes |
| `grp_khan-academy-2013` | parts 1–2 + all-in-one | yes |
| `grp_lex-fridman-iii` | parts 1–5 | no |
| `grp_third-row-tesla` | parts I–III | no |
| `grp_tesla-ai-day-2021` | presentation I, II, Tesla Bot & Q&A | no |
| `grp_ted-2022` | parts 1–2 | no |
| `grp_ron-baron-2022` | parts I–II | no |
| `grp_codecon-2021` | parts I–II | no |
| `grp_neuralink-2020` | presentation, Q&A | no |
| `grp_axel-springer-2020` | award interview, pioneers talk (different conversations, same event — grouped to be safe) | no |

## 2. Source manifest — `data/sources.json` (M1 → M2, committed)

A JSON array, one object per post found in the English category, sorted by `interview_id`:

```json
{
  "interview_id": "emi_20210216_1-on-1-with-sandy-munro-english",
  "group_id": "emi_20210216_1-on-1-with-sandy-munro-english",
  "part": null,
  "superseded_by": null,
  "superseded_overlap": null,
  "title": "1-on-1 with Sandy Munro",
  "published_date": "2021-02-16",
  "source_url": "https://elonmuskinterviews.wordpress.com/2021/02/16/1-on-1-with-sandy-munro-english/",
  "source_website": "elonmuskinterviews.wordpress.com",
  "language": "en",
  "speakers": ["Elon Musk", "Sandy Munro"],
  "n_turns": 92,
  "n_elon_turns": 46,
  "n_paragraphs": 121,
  "n_blockquotes_excluded": 0,
  "content_hash": "sha256:…",
  "status": "ok",
  "error": null,
  "duplicate_of": null,
  "retrieved_at": "2026-12-02T10:00:00Z",
  "raw_path": "data/raw/emi_20210216_1-on-1-with-sandy-munro-english.json"
}
```

| Field | Meaning |
|---|---|
| `status` | `ok` — raw file written · `failed` — page could not be fetched (see `error`) · `no_transcript` — page loaded but no speaker-labelled turns found · `duplicate` — same transcript content as `duplicate_of` |
| `raw_path` | Set only when `status == "ok"`, otherwise `null` |
| `content_hash` | SHA-256 of the transcript turns (see §3). `null` unless a transcript was parsed |
| `speakers` | Sorted list of normalized speaker names present in the transcript |
| numbers in the example | Munro values from the independent browser-side reference parse on 2026-12-02 (see `HANDOFF_M1_M2.md` §4) |

## 3. Raw interview — `data/raw/<interview_id>.json` (M1 → M2, git-ignored)

```json
{
  "interview_id": "emi_…",
  "group_id": "…",
  "part": null,
  "title": "…",
  "published_date": "YYYY-MM-DD",
  "source_url": "https://…",
  "source_website": "elonmuskinterviews.wordpress.com",
  "language": "en",
  "retrieved_at": "YYYY-MM-DDTHH:MM:SSZ",
  "content_hash": "sha256:…",
  "speakers": [
    {"speaker": "Elon Musk", "role": "elon", "raw_labels": ["Elon Musk"]},
    {"speaker": "Sandy Munro", "role": "other", "raw_labels": ["Sandy Munro"]}
  ],
  "preamble": ["…intro paragraph written by the site author…"],
  "transcript": [
    {"turn": 0, "speaker_raw": "Sandy Munro", "speaker": "Sandy Munro", "role": "other", "text": "…"},
    {"turn": 1, "speaker_raw": "Elon Musk",   "speaker": "Elon Musk",   "role": "elon",  "text": "first paragraph\n\nsecond paragraph"}
  ]
}
```

### Page structure (observed 2026-12-02 on 7 posts)

| What | Where in the HTML |
|---|---|
| Title | `h1.entry-title` |
| Published date | `time.entry-date.published[datetime]` (also in the URL) |
| Canonical URL | `link[rel=canonical]` |
| Transcript | `<p>` elements inside `div.entry-content`, at any depth, in page order — except inside the containers below |
| Speaker label | bold text (`<strong>`/`<b>`) at the very start of a `<p>`, ending with `:` |
| Not transcript | `<figure>`/`<figcaption>` (images), `<blockquote>` (pull quotes that repeat transcript lines), `nav`, `aside`, `form`, `script`/`style`, elements with class `sharedaddy` / `jp-relatedposts` / `wp-block-embed`, and ad/Jetpack containers whose `id` starts with `atatags` or `jp-` |

Label variants seen: `<strong>Elon Musk:</strong>`, `<strong>Elon Musk: </strong>` (trailing space or `&nbsp;`),
`<strong>Joe</strong>&nbsp;<strong>Rogan</strong><strong>:&nbsp;</strong>` (label split over several bold tags),
`<strong>Peter</strong>:` (colon outside the bold), `<strong>Paul :</strong>` (space before colon).

### Rules

1. **A turn** starts at a transcript `<p>` whose leading bold text contains a `:` (the label is the bold text before the first `:`), or whose leading bold text is directly followed by `:`. An unbolded label followed by `:` also starts a turn if the exact label appears as a bold speaker label elsewhere on the same page. A label longer than 8 words or containing `.`, `?` or `!` is not a bold label. Following `<p>` without a recognized label are continuation paragraphs of the same turn, joined with `"\n\n"`. Each label starts a new turn, even if it is the same speaker as the previous turn.
2. **`preamble`** holds the site author's `<p>` paragraphs that appear *before the first speaker label* (summary, video link note). It is never part of `transcript`.
3. **Original wording is preserved.** Only whitespace is normalized: inside a paragraph, runs of spaces, tabs, source newlines and non-breaking spaces (U+00A0) become one space and each line is stripped. `<br>` becomes `"\n"`. Paragraphs that are empty after this are skipped. Timestamps like `(15:00)`, stage directions like `(laughs)`, `[unintelligible]` markers and typos are **kept** — removing them is M2's decision.
4. **Not text:** images, captions, pull quotes (`<blockquote>`), embedded videos, ads, share buttons, related posts and comments are excluded. The number of excluded pull quotes is recorded as `n_blockquotes_excluded` in the manifest.
5. **Speakers:**
   - `speaker_raw` — the label as on the page, without the colon, whitespace-normalized (`Paul :` → `Paul`).
   - `speaker` — `"Elon Musk"` for any label in `ELON_ALIASES`: `Elon Musk`, `Elon`, `Eon Musk` (a typo on the site), `Elon Musk (voice-over)` — the full list of variants found among the 100 distinct labels on 2026-12-02; otherwise the raw label with whitespace normalized. Spelling variants of other people (e.g. `Jamie` / `Jaime`) are **not** merged.
   - `role` — `elon` (an Elon alias), `unknown` (label names several people — it contains `&`, `+`, `/`, `,` or the word `and` in any case, e.g. `Elon & Franz`, `Elon+Drew` — or is explicitly unknown, e.g. `Unknown`, `?`), otherwise `other`. `Andrew` or `Brandon` are single names (`and` must be a whole word).
   - If the page gives no name, the label is kept as written (e.g. `Interviewer`). Names are never invented.
6. **`content_hash`** = `"sha256:"` + SHA-256 of `json.dumps([[t.speaker_raw, t.text] for t in transcript], ensure_ascii=False, separators=(",", ":"))` encoded as UTF-8. It does not depend on `retrieved_at`, so re-running on unchanged pages gives the same hash.
7. **Missing values** are `null` (or `[]` for lists). Nothing is guessed.
8. **Duplicates:** the same normalized URL is collected once. Across the **whole manifest** (also on `--sample`/`--only` runs), a post whose `content_hash` equals an earlier post's (in `interview_id` order) gets `status: "duplicate"`, `duplicate_of`, and no raw file.
9. **Encoding:** UTF-8, `ensure_ascii=False`, 2-space indent, trailing newline.
10. **No stale raw files:** after every run, `data/raw/<id>.json` exists only for entries whose status is `ok`. If a post changes to `failed`, `no_transcript` or `duplicate`, its old raw file is deleted (the HTML cache stays in `data/raw/_html/`).
11. **Polite and conservative collection:** the collector reads `robots.txt` first and stops without collecting anything (exit code 2) if it cannot be fetched or does not return HTTP 200; disallowed URLs are recorded as `failed` with `error: "disallowed by robots.txt"`. If the category listing stops at `MAX_CATEGORY_PAGES` while an "older posts" link still exists, it logs a warning, keeps the existing manifest entries it did not reach, and exits with code 1.

## 4. Final dataset — `data/elon_qa.json` (M2 → M3, M4)

A JSON array of objects (owned by M2; listed here so the interfaces line up):

```json
{
  "id": "emi_20210216_1-on-1-with-sandy-munro-english_q003",
  "question": "string",
  "answer": "string",
  "interview_id": "emi_20210216_1-on-1-with-sandy-munro-english",
  "group_id": "emi_20210216_1-on-1-with-sandy-munro-english",
  "split": "train | validation | test"
}
```

Rules:
- `answer` must come from a turn with `role == "elon"`; `question` from a turn with `role == "other"`. Turns with `role == "unknown"` are not used as answers.
- Split ratio ≈ 80 / 10 / 10 by pair count, **assigned per `group_id`**, not per row or post. The frozen mapping is `data/split_groups.json`; unknown or missing groups stop dataset generation.
- The mapping replaces the original seed-42 group-count assignment, whose test set had 43 pairs. Do not change the mapping after M3 starts training. Models already trained on the prior assignment must be retrained and re-evaluated before comparison.
- Defaults: min question 8, min answer 15, max question 1500 and max answer 2500 characters; skip posts with fewer than 5 Elon turns. Remove timestamps at the start and a short list of stage directions. A pair containing a known speaker label at a paragraph start is excluded for review.
- `group_id` in `elon_qa.json` is **proposed** by M1; M2 may instead keep it in a separate manifest.

## 5. M1 → M2 handoff and acceptance

Handoff details: [`HANDOFF_M1_M2.md`](HANDOFF_M1_M2.md).

- [ ] `python scripts/validate_raw.py` passes: every `ok` manifest entry has a raw file matching §3, IDs are unique and URL-derived, hashes recompute.
- [ ] M2 can load every raw file and separate Elon turns from others with no manual fixes.
- [ ] Early sample (3 interviews, including one multi-part post) delivered before the full set.
- [ ] Re-running the collector produces the same IDs and content hashes.

## 6. Open items for team confirmation

| # | Question | Owner |
|---|---|---|
| 1 | Is `group_id` stored in `elon_qa.json` or in a separate split manifest? | M2 |
| 2 | Should presentation-style posts (few Q&A turns, e.g. Battery Day) be excluded? M1 reports `n_turns` / `n_elon_turns` so M2 can filter. | M2 + M4 |
| 3 | Rights: `elon_qa.json` is a required public file and will contain transcript text — discuss in report §9. | All |

