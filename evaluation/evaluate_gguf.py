"""M4: evaluate deployment GGUF on the original 207 held-out questions.
Run from the repository root. Existing base/fine-tuned results are never edited.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata as md
import json
import os
import platform
import time
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = 'thehobaa/talk-like-elon'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path):
    data = {}
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            qid = row['question_id']
            if qid in data:
                raise ValueError(f'Duplicate ID: {qid}')
            data[qid] = row
    return data


def get_artifact(directory, filename=None):
    from huggingface_hub import HfApi, hf_hub_download
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / 'm4_gguf_artifact.json'
    if manifest.exists():
        info = read_json(manifest)
        if info['repo_id'] != REPO_ID or (filename and info['filename'] != filename):
            raise ValueError('Artifact changed. Use a new model directory.')
        path = directory / info['filename']
        if path.is_file() and file_hash(path) == info['sha256']:
            return path, info
        revision, filename = info['revision'], info['filename']
    else:
        remote = HfApi().model_info(REPO_ID)
        revision = remote.sha
        if not revision:
            raise ValueError('Could not resolve an immutable Hugging Face revision.')
        files = [s.rfilename for s in remote.siblings]
        candidates = [f for f in files if f.lower().endswith('.gguf') and 'q4_k_m' in f.lower()]
        print('Repository GGUF files:', [f for f in files if f.lower().endswith('.gguf')], flush=True)
        if filename is None:
            if len(candidates) != 1:
                raise ValueError(f'Expected one Q4_K_M file, found {candidates}. Pass --filename with the exact name after verifying with M5.')
            filename = candidates[0]
        if filename not in files or not filename.lower().endswith('.gguf'):
            raise ValueError('Selected GGUF file does not exist in the repository.')
    print(f'Downloading {REPO_ID}/{filename} at {revision}', flush=True)
    path = Path(hf_hub_download(repo_id=REPO_ID, filename=filename, revision=revision, local_dir=directory))
    info = {'repo_id': REPO_ID, 'revision': revision, 'filename': filename,
            'sha256': file_hash(path), 'size_bytes': path.stat().st_size}
    write_json(manifest, info)
    return path, info


def validate_inputs(folder, adapter):
    meta = read_json(folder / 'results.meta.json')
    paired = load_jsonl(folder / 'results.jsonl')
    raw = (ROOT / 'data/elon_qa.json').read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(raw).hexdigest() != meta['dataset_sha256']:
        raise ValueError('Dataset hash differs from the paired evaluation.')
    data = [r for r in json.loads(raw) if r['split'] == 'test']
    if len(data) != meta['test_count'] or len(paired) != len(data) or set(paired) != {r['id'] for r in data}:
        raise ValueError('Expected complete paired results for the exact held-out test split.')
    for r in data:
        old = paired[r['id']]
        if (old['question'], old['reference'], old['group_id']) != (r['question'], r['answer'], r['group_id']):
            raise ValueError(f'Paired results differ from dataset: {r["id"]}')
        if not all(k in old for k in ('base', 'fine_tuned')):
            raise ValueError('Missing paired model results.')
    for name, expected in meta['adapter_files_sha256'].items():
        if file_hash(adapter / name) != expected:
            raise ValueError(f'Adapter artifact differs from previous evaluation: {name}')
    if meta['temperature'] != 0 or meta['do_sample'] or meta['num_beams'] != 1:
        raise ValueError('This evaluator expects the original greedy-decoding protocol.')
    return meta, paired, data


def summarize(done, expected):
    values = [r['quantized'] for r in done.values()]
    return {'completed': len(values), 'expected': expected, 'complete': len(values) == expected,
            'quantized': {'mean_rouge_l': round(mean(v['rouge_l'] for v in values), 4),
                          'mean_latency_ms': round(mean(v['latency_ms'] for v in values), 2),
                          'mean_generated_tokens': round(mean(v['generated_tokens'] for v in values), 2),
                          'empty_answers': sum(not v['answer'] for v in values),
                          'token_limit_hits': sum(v['hit_token_limit'] for v in values)}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model-dir', type=Path, required=True)
    p.add_argument('--adapter', type=Path)
    p.add_argument('--filename', help='Exact remote GGUF filename if auto-detection is ambiguous.')
    p.add_argument('--download-only', action='store_true')
    p.add_argument('--limit', type=int)
    p.add_argument('--threads', type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)))
    args = p.parse_args()
    if args.limit is not None and args.limit < 1 or args.threads < 1:
        p.error('limit and threads must be positive')
    if not args.download_only and args.adapter is None:
        p.error('--adapter is required for evaluation')
    if args.model_dir.resolve().is_relative_to(ROOT.resolve()):
        p.error('Store model weights outside the Git repository.')
    model_path, artifact = get_artifact(args.model_dir, args.filename)
    print(json.dumps(artifact, indent=2), flush=True)
    if args.download_only:
        return

    from llama_cpp import Llama
    from transformers import AutoTokenizer
    from rouge_score import rouge_scorer
    from tqdm import tqdm
    folder = ROOT / 'evaluation'
    meta, paired, data = validate_inputs(folder, args.adapter)
    selected = data[:args.limit]
    out = folder / 'results.quantized.jsonl'
    run_meta = folder / 'results.quantized.meta.json'
    done = load_jsonl(out)
    if done and not run_meta.exists():
        raise ValueError('Cannot resume without run metadata.')
    for qid, row in done.items():
        if qid not in paired or any(row[k] != paired[qid][k] for k in ('question', 'reference', 'group_id')):
            raise ValueError(f'Existing quantized result does not match paired results: {qid}')
        if 'quantized' not in row:
            raise ValueError(f'Incomplete quantized result: {qid}')
    tokenizer = AutoTokenizer.from_pretrained(str(args.adapter))
    seed = meta['seed']
    max_tokens = meta['max_new_tokens']
    print('Loading GGUF on CPU...', flush=True)
    llm = Llama(model_path=str(model_path), n_gpu_layers=0, n_ctx=2048,
                n_threads=args.threads, seed=seed, verbose=False)
    file_type = str(llm.metadata.get('general.file_type', ''))
    # GGUF general.file_type 15 is MOSTLY_Q4_K_M (llama.cpp model ftype).
    if file_type != '15':
        raise ValueError(f'Expected GGUF general.file_type=15 (Q4_K_M), got {file_type!r}. Verify artifact with M5.')
    manifest = {'artifact': artifact, 'gguf_file_type': file_type,
                'gguf_architecture': llm.metadata.get('general.architecture'),
                'dataset_sha256': meta['dataset_sha256'], 'test_count': len(data), 'split': 'test',
                'system_prompt': meta['system_prompt'], 'seed': seed, 'max_new_tokens': max_tokens,
                'temperature': 0.0, 'do_sample': False, 'num_beams': 1,
                'repeat_penalty': 1.0, 'frequency_penalty': 0.0, 'presence_penalty': 0.0,
                'runtime': 'llama.cpp via llama-cpp-python', 'device': 'CPU', 'n_gpu_layers': 0,
                'threads': args.threads, 'context_size': 2048, 'os': platform.platform(),
                'processor': platform.processor(), 'python': platform.python_version(),
                'versions': {x: md.version(x) for x in ('llama-cpp-python', 'transformers', 'rouge-score')},
                'prompt': 'M3 adapter tokenizer chat template, with token-ID equality checked against GGUF tokenizer',
                'latency_scope': 'Wall-clock CPU completion, including decoding; one unscored warm-up per run; not hardware-controlled vs GPU',
                'token_count_scope': 'llama.cpp completion usage; EOS accounting may differ from Transformers',
                'rouge': meta['rouge'], 'paired_results_sha256': file_hash(folder / 'results.jsonl'),
                'paired_adapter_files_sha256': meta['adapter_files_sha256']}
    if run_meta.exists() and read_json(run_meta) != manifest:
        raise ValueError('Run metadata changed. Do not mix results from different artifacts/settings.')
    write_json(run_meta, manifest)
    scorer = rouge_scorer.RougeScorer(['rougeL'], use_stemmer=True)

    def generate(question):
        messages = [{'role': 'system', 'content': meta['system_prompt']}, {'role': 'user', 'content': question}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        hf_ids = tokenizer(prompt, add_special_tokens=False)['input_ids']
        ids = llm.tokenize(prompt.encode('utf-8'), add_bos=False, special=True)
        if list(hf_ids) != list(ids):
            raise ValueError('GGUF and original tokenizer produced different prompt IDs; verify export before scoring.')
        if len(ids) + max_tokens > 2048:
            raise ValueError('Prompt exceeds the fixed context budget.')
        llm.reset()
        start = time.perf_counter()
        result = llm.create_completion(prompt=ids, max_tokens=max_tokens, temperature=0.0,
                                       top_k=0, top_p=1.0, min_p=0.0, typical_p=1.0,
                                       repeat_penalty=1.0, frequency_penalty=0.0, presence_penalty=0.0,
                                       seed=seed, echo=False, stream=False)
        elapsed = time.perf_counter() - start
        choice = result['choices'][0]
        count = result['usage']['completion_tokens']
        return {'answer': choice['text'].strip(), 'latency_ms': round(elapsed * 1000, 2),
                'generated_tokens': count, 'tokens_per_second': round(count / elapsed, 2),
                'hit_token_limit': choice['finish_reason'] == 'length' or count >= max_tokens,
                'finish_reason': choice['finish_reason']}

    pending = [r for r in selected if r['id'] not in done]
    if pending:
        print('Unscored warm-up...', flush=True)
        generate('Explain why engineering trade-offs matter.')
    with out.open('a', encoding='utf-8') as handle:
        for r in tqdm(pending, desc='GGUF evaluation'):
            answer = generate(r['question'])
            answer['rouge_l'] = scorer.score(r['answer'], answer['answer'])['rougeL'].fmeasure
            row = {'question_id': r['id'], 'group_id': r['group_id'], 'question': r['question'],
                   'reference': r['answer'], 'quantized': answer}
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
            handle.flush()
            done[r['id']] = row
    summary = summarize(done, len(data))
    write_json(folder / 'results.quantized.summary.json', summary)
    print(json.dumps(summary, indent=2))
    if summary['complete']:
        combined = folder / 'results.all_models.jsonl'
        with combined.open('w', encoding='utf-8') as f:
            for r in data:
                f.write(json.dumps({**paired[r['id']], 'quantized': done[r['id']]['quantized']}, ensure_ascii=False) + '\n')
        print('Combined results:', combined)
    print('Original paired results preserved. Human ratings and M5 adapter lineage confirmation remain separate.')


if __name__ == '__main__':
    main()
