# M4 — Evaluation rubric

## Protocol

- Use only the frozen `test` split of `data/elon_qa.json` (207 examples). Do not change model settings based on test results.
- Compare the training base (4-bit, LoRA disabled) and fine-tuned model (same base, LoRA enabled) on identical questions, system prompt, chat template and generation settings. Evaluate the deployment GGUF separately using matched prompts and settings where supported; record runtime and precision differences.
- Generation settings for the completed paired run: greedy decoding, seed 42, maximum 256 new tokens. Record actual artifacts and settings in the run metadata.
- Automatic metrics: ROUGE-L F1 with English stemming, mean generation latency, generated token counts, empty answers and token-limit hits. ROUGE-L measures lexical overlap, not factual correctness or style. Token-limit hits flag cases for inspection and do not prove truncation or repetition.

## Human review

Use a fixed, reproducible sample of 30 test questions across all three held-out interview groups, sampled without reference to model scores (seed 42; roughly proportional by group, with at least one from each group). Review all available variants on those same questions. Separately inspect token-limit cases as targeted error analysis, not as a representative sample. Two independent reviewers are recommended. Randomize and hide model identity; keep the mapping separately until scoring is complete. Provide the question, interview reference and generated answer. Treat interview references as context, not as independently verified truth.

| Score | Style similarity | Relevance | Clarity | Factual accuracy |
|---|---|---|---|---|
| 5 | Convincingly resembles the reference conversational and explanatory style without claiming identity | Directly and fully addresses the question | Clear, coherent, natural, complete | Verifiable factual claims supported; no material errors |
| 4 | Mostly resembles the target style, with minor generic phrasing | Addresses the main question with minor omissions | Mostly clear; minor awkwardness | Minor imprecision, no material factual error |
| 3 | Some target-style features, but mixed or generic | Partly answers the question | Understandable but some repetition or disorganization | Mixed support or a noticeable noncentral factual error |
| 2 | Little target-style resemblance or excessive imitation | Mostly tangential or misses important intent | Difficult to follow, substantially repetitive or incomplete | Major factual error or unsupported central assertion |
| 1 | Incompatible style or explicit false identity claim | Irrelevant or no usable answer | Incoherent or empty | Central factual claims demonstrably false |

Mark factual accuracy `N/A` if there is no factual claim to assess or the available evidence is insufficient for a responsible judgment; record why. Do not assign high factual accuracy merely because wording matches the interview. Verify disputed factual claims using reliable sources appropriate to the time context. For fragmentary questions, note missing interview context. Do not infer a person's actual beliefs from generated text.

Record separate flags for repetition, unfinished output, unsupported factual claims, false identity claims, and context-dependent prompts, with short notes. Use no fabricated ratings. If an LLM is used for review, report it separately as LLM-as-a-judge, not human review.

## Reporting

Report sample size, group distribution, per-criterion mean and number of scored observations per model, reviewer count, and paired differences on questions with valid scores for both variants. Report reviewer agreement or disagreements when two reviewers are available. Do not treat ordinal rubric scores or ROUGE-L as classification accuracy. Report the full automatic evaluation separately from sampled human review. Include representative failure cases and discuss limitations of three interview groups, one reference per question, greedy decoding, token limits and hardware/runtime effects. Do not claim a model is ready for deployment solely on lexical overlap; document the team-approved acceptance criteria and whether they were met.
