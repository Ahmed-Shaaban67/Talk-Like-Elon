"""Offline analysis and blind review preparation for the completed M4 run.

Run from repository root: python evaluation/analyze_all_models.py
No GPU or external dependencies needed. Do not regenerate review CSVs after scoring.
"""
import argparse
import csv
import json
import math
import hashlib
import random
import re
from collections import Counter
from pathlib import Path
from statistics import mean, median

VARIANTS = ("base", "fine_tuned", "quantized")
SEED = 42
SAMPLE_SIZE = 30
THRESHOLD = 0.25

def repetition_ratio(answer):
    words = re.findall(r"\b[\w]+(?:['’][\w]+)?\b", answer.lower())
    grams = list(zip(*(words[i:] for i in range(4))))
    return 1 - len(set(grams)) / len(grams) if grams else 0.0

def write_csv(path, records, fields=None):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields or list(records[0]))
        writer.writeheader()
        writer.writerows(records)

def analyze(rows):
    metrics = {}
    for variant in VARIANTS:
        items = [r[variant] for r in rows]
        ratios = [repetition_ratio(x["answer"]) for x in items]
        metrics[variant] = {
            "count": len(items),
            "mean_rouge_l": mean(x["rouge_l"] for x in items),
            "mean_latency_ms": mean(x["latency_ms"] for x in items),
            "median_latency_ms": median(x["latency_ms"] for x in items),
            "mean_tokens_per_second": mean(x["tokens_per_second"] for x in items),
            "mean_generated_tokens": mean(x["generated_tokens"] for x in items),
            "empty_answers": sum(not x["answer"].strip() for x in items),
            "token_limit_hits": sum(x["hit_token_limit"] for x in items),
            "high_repetition_flags": sum(v >= THRESHOLD for v in ratios),
            "limit_and_repetition": sum(x["hit_token_limit"] and v >= THRESHOLD for x,v in zip(items,ratios)),
            "aggregate_tokens_per_second": 1000*sum(x["generated_tokens"] for x in items)/sum(x["latency_ms"] for x in items),
            "finish_reasons": dict(Counter(x.get("finish_reason", "not_recorded") for x in items)),
        }
    return metrics

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=Path("evaluation/results.all_models.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("evaluation/review_all_models"))
    args = parser.parse_args()
    rows = [json.loads(x) for x in args.results.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    ids = [x["question_id"] for x in rows]
    if len(rows) != 207 or len(set(ids)) != 207:
        raise ValueError("Expected 207 unique questions with all three variants.")
    # Verify both original files against the joined records and metadata.
    folder = args.results.parent
    original = folder / "results.jsonl"
    qpath = folder / "results.quantized.jsonl"
    meta = json.loads((folder / "results.quantized.meta.json").read_text(encoding="utf-8-sig"))
    paired_meta = json.loads((folder / "results.meta.json").read_text(encoding="utf-8-sig"))
    if hashlib.sha256(original.read_bytes()).hexdigest() != meta["paired_results_sha256"]:
        raise ValueError("Original paired results hash mismatch")
    for k in ("dataset_sha256", "split", "test_count", "system_prompt", "seed", "max_new_tokens", "temperature", "do_sample", "num_beams"):
        if meta[k] != paired_meta[k]:
            raise ValueError(f"Metadata mismatch: {k}")
    if meta["paired_adapter_files_sha256"] != paired_meta["adapter_files_sha256"]:
        raise ValueError("Paired adapter hashes mismatch")
    for path, excluded in ((original, {"quantized"}), (qpath, {"base", "fine_tuned"})):
        entries = [json.loads(x) for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
        if len(entries) != 207 or {r["question_id"] for r in entries} != set(ids):
            raise ValueError(f"Incomplete or duplicate source: {path}")
        source = {r["question_id"]:r for r in entries}
        if any({k:v for k,v in r.items() if k not in excluded} != source[r["question_id"]] for r in rows):
            raise ValueError(f"Joined results differ from {path}")
    args.out.mkdir(parents=True, exist_ok=True)
    groups = Counter(r["group_id"] for r in rows)
    quotas = {g: SAMPLE_SIZE*n/len(rows) for g,n in groups.items()}
    counts = {g: math.floor(v) for g,v in quotas.items()}
    for g in sorted(quotas, key=lambda g: (-(quotas[g]-counts[g]),g))[:SAMPLE_SIZE-sum(counts.values())]:
        counts[g] += 1
    rng = random.Random(SEED)
    sample = []
    for g in sorted(groups):
        pool = sorted((r for r in rows if r["group_id"] == g),key=lambda r:r["question_id"])
        sample.extend(rng.sample(pool, counts[g]))
    # Randomize answer order independently of model scores; identical blind IDs for both raters.
    candidates = [(r,v) for r in sample for v in VARIANTS]
    rng.shuffle(candidates)
    blind, key = [], []
    for i,(r,v) in enumerate(candidates,1):
        rid = f"R{i:03d}"
        blind.append(dict(review_id=rid,question=r["question"],reference=r["reference"],
                          generated_answer=r[v]["answer"],style_similarity="",relevance="",clarity="",
                          factual_accuracy="",repetition="",unfinished="",unsupported_claim="",
                          false_identity_claim="",context_dependent="",notes=""))
        key.append(dict(review_id=rid,question_id=r["question_id"],group_id=r["group_id"],model=v))
    for name in ("reviewer_A.csv","reviewer_B.csv","blind_key.csv"):
        if (args.out/name).exists():
            raise FileExistsError(f"{args.out/name} exists; use a new --out folder to protect scores.")
    write_csv(args.out/"reviewer_A.csv",blind)
    write_csv(args.out/"reviewer_B.csv",blind)
    write_csv(args.out/"blind_key.csv",key)
    metrics = analyze(rows)
    comparisons = {}
    for left,right in (("fine_tuned","base"),("quantized","fine_tuned"),("quantized","base")):
        differences = [r[left]["rouge_l"]-r[right]["rouge_l"] for r in rows]
        comparisons[f"{left}_vs_{right}"] = {"left_higher":sum(d>0 for d in differences),"right_higher":sum(d<0 for d in differences),"ties":sum(d==0 for d in differences),"mean_delta":mean(differences)}
    payload = {"total_questions":len(rows),"seed":SEED,"sample_counts":counts,"group_counts":dict(groups),
               "repetition_threshold":THRESHOLD,"models":metrics,
               "rouge_paired":comparisons,
               "by_group":{g:analyze([r for r in rows if r["group_id"]==g]) for g in sorted(groups)}}
    (args.out/"analysis_summary.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
    flagged = []
    for r in rows:
        for v in VARIANTS:
            x = r[v]
            ratio = repetition_ratio(x["answer"])
            if x["hit_token_limit"] or ratio >= THRESHOLD:
                flagged.append(dict(question_id=r["question_id"],group_id=r["group_id"],model=v,
                                    repeated_4gram_ratio=round(ratio,6),hit_token_limit=x["hit_token_limit"],
                                    question=r["question"],reference=r["reference"],answer=x["answer"]))
    flagged.sort(key=lambda x:(-x["repeated_4gram_ratio"],x["question_id"],x["model"]))
    write_csv(args.out/"flagged_cases.csv",flagged)
    print(json.dumps(payload,indent=2))

if __name__ == "__main__":
    main()
