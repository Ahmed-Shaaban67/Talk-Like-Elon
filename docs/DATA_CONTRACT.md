# Data Contract — M1 · M2 · M3 · M4

Status: **DRAFT** — approve by PR review from M1, M2, M3, M4.

## 1. Source manifest — `data/sources.json` (M1 → M2)

A JSON array, one object per interview:

```json
{
  "interview_id": "interview_001",
  "title": "string",
  "date": "YYYY-MM-DD or null",
  "source_url": "https://...",
  "retrieved_at": "YYYY-MM-DDTHH:MM:SSZ",
  "status": "ok | failed | skipped",
  "error": "string or null",
  "n_turns": 0,
  "raw_path": "data/raw/interview_001.json"
}
```

## 2. Raw interview — `data/raw/<interview_id>.json` (M1 → M2)

```json
{
  "interview_id": "interview_001",
  "title": "string",
  "date": "YYYY-MM-DD or null",
  "source_url": "https://...",
  "speakers": ["Interviewer", "Elon Musk"],
  "transcript": [
    {"turn": 0, "speaker": "Interviewer", "text": "..."},
    {"turn": 1, "speaker": "Elon Musk", "text": "..."}
  ]
}
```

Rules:
- `interview_id` = `interview_` + 3-digit zero-padded number, unique, never reused.
- Elon is always written exactly `Elon Musk`. Interviewers keep their real name if known, otherwise `Interviewer`.
- `text` is the original wording — no paraphrasing or correction. Only whitespace is normalized.
- Files are UTF-8, `ensure_ascii=False`, 2-space indent.
- Duplicate interviews (same URL or same content) are skipped and logged in `sources.json` with `status: "skipped"`.

## 3. Final dataset — `data/elon_qa.json` (M2 → M3, M4)

A JSON array of objects:

```json
{
  "id": "interview_001_q003",
  "question": "string",
  "answer": "string",
  "interview_id": "interview_001",
  "split": "train | validation | test"
}
```

Rules:
- `answer` must be spoken by `Elon Musk`; `question` by someone else.
- Split ratio ≈ 80 / 10 / 10, **assigned per interview, not per row** (all pairs of one interview share a split).
- Split is fixed with a seed (`42`) and never changes after M3 starts training.
- Length limits / filtering rules: _to be set by M2 and recorded here._

## 4. Acceptance criteria (M1 → M2 handoff)

- [ ] `sources.json` validates against §1, every `ok` entry has a raw file.
- [ ] M2 can load every raw file and separate Elon turns from others with no manual fixes.
- [ ] Early sample (≥ 3 interviews) delivered before the full set.
