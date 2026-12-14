"""M4: paired evaluation of the 4-bit training base with LoRA off/on.

Run from the repository root. Each completed question is saved immediately.
The final GGUF evaluation and human review are separate stages.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
import platform
import time
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_test_data(path: Path, expected_hash: str):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    actual_hash = sha256(raw)
    if actual_hash != expected_hash.lower():
        raise ValueError(f"Dataset hash mismatch: {actual_hash}")
    rows = json.loads(raw)
    ids, groups = set(), {}
    for row in rows:
        qid, split, group = row["id"], row["split"], row["group_id"]
        if qid in ids or split not in {"train", "validation", "test"}:
            raise ValueError(f"Invalid ID or split: {qid}")
        if not row["question"].strip() or not row["answer"].strip():
            raise ValueError(f"Empty question or reference: {qid}")
        ids.add(qid)
        if groups.setdefault(group, split) != split:
            raise ValueError(f"Cross-split group: {group}")
    tests = [r for r in rows if r["split"] == "test"]
    if not tests:
        raise ValueError("No held-out test examples")
    return tests, actual_hash, Counter(r["split"] for r in rows)


def load_results(path: Path):
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            qid = row["question_id"]
            if qid in done:
                raise ValueError(f"Duplicate result: {qid}")
            done[qid] = row
    return done


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", required=True, type=Path)
    parser.add_argument("--limit", type=int, default=None,
                        help="Evaluate the first N test questions; omit for all.")
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation/results.jsonl")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from rouge_score import rouge_scorer
    from tqdm import tqdm

    experiment = json.loads((ROOT / "experiments/m3/experiment.json").read_text(encoding="utf-8"))
    rows, dataset_hash, counts = load_test_data(ROOT / "data/elon_qa.json", experiment["dataset_sha256"])
    selected = rows[:args.limit]
    seed = experiment["seed"]
    system_prompt = experiment["system_prompt"]
    base_id = experiment["training_model"]
    max_tokens = 256
    adapter_config = json.loads((args.adapter / "adapter_config.json").read_text(encoding="utf-8"))
    if adapter_config["base_model_name_or_path"] != base_id:
        raise ValueError("Adapter base does not match M3 experiment")
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this evaluation configuration")

    out = args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest_path = out.with_suffix(".meta.json")
    done = load_results(out)
    row_map = {r["id"]: r for r in rows}
    for qid, result in done.items():
        if qid not in row_map or result["question"] != row_map[qid]["question"] or result["reference"] != row_map[qid]["answer"]:
            raise ValueError(f"Existing result does not match the dataset: {qid}")
        if not all(key in result for key in ("base", "fine_tuned")):
            raise ValueError(f"Incomplete existing result: {qid}")
    if done and not manifest_path.exists():
        raise ValueError("Cannot resume results without their run metadata")
    print("Dataset SHA256:", dataset_hash)
    print("Split counts:", dict(counts))
    print(f"Selected: {len(selected)} / {len(rows)} | Existing: {len(done)}")
    print("Loading tokenizer and 4-bit base model...")
    tokenizer = AutoTokenizer.from_pretrained(str(args.adapter))
    base = AutoModelForCausalLM.from_pretrained(base_id, device_map={"": 0}, dtype="auto")
    revision = getattr(base.config, "_commit_hash", None)
    model = PeftModel.from_pretrained(base, str(args.adapter), is_trainable=False)
    model.eval()

    manifest = {
        "dataset_sha256": dataset_hash,
        "base_model": base_id,
        "base_model_revision": revision,
        "adapter_files_sha256": {p.name: sha256(p.read_bytes()) for p in sorted(args.adapter.iterdir())
                                 if p.is_file() and p.name in {"adapter_model.safetensors", "adapter_config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja"}},
        "system_prompt": system_prompt,
        "split": "test", "test_count": len(rows), "seed": seed,
        "max_new_tokens": max_tokens, "temperature": 0.0, "do_sample": False,
        "num_beams": 1,
        "runtime": "Transformers + PEFT + bitsandbytes (4-bit); same base with adapter off/on",
        "gpu": torch.cuda.get_device_name(0), "cuda": torch.version.cuda,
        "python": platform.python_version(), "os": platform.platform(),
        "versions": {p: metadata.version(p) for p in ("torch", "transformers", "peft", "accelerate", "bitsandbytes", "rouge-score")},
        "latency_scope": "Synchronized GPU generation only; one unscored warm-up per variant per run",
        "rouge": "ROUGE-L F1 (English stemming enabled)",
    }
    if manifest_path.exists():
        if json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
            raise ValueError("Run configuration changed; choose a new --output rather than mixing results")
    else:
        write_json(manifest_path, manifest)

    scorer = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)

    def generate(question):
        messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": question}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to("cuda")
        torch.manual_seed(seed)
        torch.cuda.synchronize()
        start = time.perf_counter()
        with torch.inference_mode():
            output = model.generate(**inputs, max_new_tokens=max_tokens, do_sample=False,
                                    num_beams=1, pad_token_id=tokenizer.eos_token_id)
        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        tokens = output[0, inputs["input_ids"].shape[1]:]
        count = int(tokens.numel())
        return {"answer": tokenizer.decode(tokens, skip_special_tokens=True).strip(),
                "latency_ms": round(elapsed * 1000, 2), "generated_tokens": count,
                "tokens_per_second": round(count / elapsed, 2) if elapsed else None,
                "hit_token_limit": count >= max_tokens}

    pending = [r for r in selected if r["id"] not in done]
    if pending:
        print("Warming up both variants...")
        with model.disable_adapter():
            generate("Explain why engineering trade-offs matter.")
        generate("Explain why engineering trade-offs matter.")
    with out.open("a", encoding="utf-8") as handle:
        for row in tqdm(pending, desc="Paired evaluation"):
            question, reference = row["question"], row["answer"]
            with model.disable_adapter():
                base_result = generate(question)
            fine_result = generate(question)
            for result in (base_result, fine_result):
                result["rouge_l"] = scorer.score(reference, result["answer"])["rougeL"].fmeasure
            result = {"question_id": row["id"], "group_id": row["group_id"], "question": question,
                      "reference": reference, "base": base_result, "fine_tuned": fine_result}
            handle.write(json.dumps(result, ensure_ascii=False) + "\n")
            handle.flush()
            done[row["id"]] = result

    summary = {"completed": len(done), "expected": len(rows), "complete": len(done) == len(rows)}
    for variant in ("base", "fine_tuned"):
        values = [r[variant] for r in done.values()]
        summary[variant] = {
            "mean_rouge_l": round(mean(v["rouge_l"] for v in values), 4),
            "mean_latency_ms": round(mean(v["latency_ms"] for v in values), 2),
            "mean_generated_tokens": round(mean(v["generated_tokens"] for v in values), 2),
            "empty_answers": sum(not v["answer"] for v in values),
            "token_limit_hits": sum(v["hit_token_limit"] for v in values),
        }
    write_json(out.with_suffix(".summary.json"), summary)
    print(json.dumps(summary, indent=2))
    print("Results:", out)
    print("Human style, relevance, clarity and factual accuracy scores are still pending.")


if __name__ == "__main__":
    main()
