# M4 — Three-model evaluation report

**Status:** Automatic evaluation complete. Human ratings, M5 export lineage confirmation, and team acceptance decision pending.

## Protocol and reproducibility

The fixed held-out test set contains 207 distinct questions from three interview groups (Battery Day 87, Khan Academy 83, Bill Maher 37). The 621 generated answers are matched by question ID. The joined results preserve every field of both original result files. The paired results SHA256 matches the value in the GGUF metadata. Dataset SHA256: `12755a4a59634fbc6e381b4473650dcc97e24d5a4bbbb5730c507a6791ea9185`.

The base is `unsloth/Qwen2.5-3B-Instruct-bnb-4bit` at revision `2672b588848527e456d320c11926c794539f47d5`. The fine-tuned comparison uses the same 4-bit base with LoRA enabled, versus disabled. Both run on an RTX 4060 Laptop GPU using Transformers 5.17.0, PEFT 0.21.2, bitsandbytes 0.51.0 and PyTorch 2.11.0+cu128. The deployment artifact is `thehobaa/talk-like-elon/talk-like-elon-Q4_K_M.gguf`, revision `8da25581d2ddcf354f8688c2c476ff9f7b2da7d5`, SHA256 `d615240e43ae27d865267c1b237fe5e0b342beeb9b4c5eb8c1fa1ca532df0946`, size 1,929,902,624 bytes (1.93 GB decimal). It runs on an Intel i9-13950HX CPU with 8 threads, context 2048, llama-cpp-python 0.3.19, no GPU layers. M5 must confirm the exported artifact derives from the evaluated adapter (`adapter_model.safetensors` SHA256 `0c952bbb592734b875e792ae0cd9519be7948870c1b62d90ffa8d269079ddac1`). The recorded local adapter hash does not establish GGUF export lineage by itself.

All variants use the same system prompt ("Answer questions in a conversational style inspired by Elon Musk. Do not claim to be Elon Musk."), seed 42, greedy decoding, maximum 256 new tokens and the same questions. GGUF metadata records prompt-token ID equality against the M3 adapter tokenizer. ROUGE-L is English-stemmed F1. GPU latency measures synchronized generation; CPU latency measures wall-clock completion including decoding. Both use unscored warm-ups. Different runtimes, precision paths and hardware prevent isolating the effect of quantization on latency or quality. EOS token accounting may differ.

## Automatic results

| Metric | Base | Fine-tuned | GGUF |
|---|---:|---:|---:|
| Mean ROUGE-L | 0.1060 | 0.1242 | 0.1073 |
| Mean latency (s) | 3.388 | 7.138 | 6.278 |
| Median latency (s) | 2.815 | 3.917 | 9.534 |
| Mean per-answer tokens/s | 23.36 | 12.48 | 18.41 |
| Aggregate tokens/s | 23.46 | 12.48 | 22.02 |
| Mean generated tokens | 79.48 | 89.10 | 138.24 |
| Empty answers | 0 | 0 | 0 |
| Token-limit hits | 4 | 44 | 104 |
| High repetition flags | 0 | 49 | 109 |
| Limit hits with high repetition | 0 | 43 | 104 |

Fine-tuning increased mean lexical overlap by 0.01822 (approximately 17.2% relative). GGUF scored 0.01689 below the fine-tuned variant (approximately 13.6% relative), and 0.00133 above base. These are not changes in factual accuracy. Fine-tuned beat base in 114 questions, lost in 90 and tied in 3. GGUF beat fine-tuned in 72, lost in 120 and tied in 15. GGUF beat base in 83, lost in 121 and tied in 3. No significance or generalization claim is made.

| Interview group | n | Base | Fine-tuned | GGUF |
|---|---:|---:|---:|---:|
| Battery Day | 87 | 0.1106 | 0.1188 | 0.1080 |
| Khan Academy | 83 | 0.1042 | 0.1328 | 0.1123 |
| Bill Maher | 37 | 0.0992 | 0.1176 | 0.0947 |

## Failure analysis

Exploratory repeated 4-gram ratio = 1 minus unique contiguous word 4-grams divided by total contiguous word 4-grams (zero for fewer than four words). Threshold >= 0.25 is a diagnostic flag, not a validated quality criterion. High repetition occurred in 0%, 23.67% and 52.66% of outputs respectively. Token-limit rates were 1.93%, 21.26% and 50.24%. All 104 GGUF limit hits were high-repetition flags; GGUF finish reasons were 104 length and 103 stop. There are 163 flagged model-answer instances in the union of these two flags across variants, not 163 distinct questions.

Example: Khan Academy `emi_20210429_khan-academys-interview-with-elon-musk-in-2013-all-in-one-version-english_q020`. Question: "Right. So even then, you were thinking of trying to do something in the space?" GGUF output begins "Yeah. I mean, I think we should have gone to Mars. I think we should have gone to Mars." It repeatedly emits the same phrase (ratio 0.9509). This is an observed repetition loop, not a statement about the real person. See flagged_cases.csv for complete examples.

The fine-tuned model improves ROUGE-L but has substantially more repetition and higher latency. The GGUF model can run on CPU with a 1.93 GB artifact, but its median latency is worse than both GPU variants despite a lower mean than the fine-tuned GPU run. The GGUF repetition and length-stop rates are concerning. Neither the root cause nor deployment acceptance is established. Potential causes include training data and EOS behavior, greedy decoding, conversion, and runtime differences. Any mitigation should be selected on validation data and assessed in a separately documented experiment rather than retroactively changing this test run.

## Human evaluation — pending

The review files use the same seed-42 stratified sample of 30 questions as the previous paired review: 13 Battery Day, 12 Khan Academy, 5 Bill Maher. Each reviewer receives 90 independently scoreable outputs, shuffled with model identity hidden. Use rubric.md: style similarity, relevance, clarity, factual accuracy (1–5; N/A for factual accuracy where appropriate). Keep blind_key.csv away from reviewers until scores are submitted. No human scores or agreement statistics have been collected. Report per-criterion means and valid counts, paired differences and reviewer agreement after independent reviews. Targeted failure inspection is separate from the representative sample.

## Conclusion and limitations

Fine-tuning improved lexical overlap on the frozen test set; the published GGUF shows lower overlap and more repetition than the fine-tuned variant while demonstrating local CPU inference. This is an end-to-end comparison, not a controlled isolation of quantization: the training baseline already uses 4-bit BNB, GGUF conversion lineage is pending, and runtimes/hardware differ. Only three interview groups and one reference per question are available, some prompts require missing context, and references do not establish independently verified facts. Greedy decoding and a fixed output cap constrain conclusions. The system should be labeled an AI simulation, not the real individual. Human assessment and team-approved acceptance criteria are required before claiming overall quality or deployment readiness.
