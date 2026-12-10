# Extractor accuracy gate result

Current extractor: `qwen2.5:7b`, held-out gate **PASSED**. It is the extractor used to score the 360-run study. The matcher and prompt were improved using the development split and an earlier full-set run, so development numbers are optimistic and the held-out numbers are the ones that count.

## `qwen2.5:7b` (current)

Gate on the held-out set (model `qwen2.5:7b`, Ollama, temperature 0, seed 0): **PASSED**.
VERIFIED recall 0.850 (need 0.80); RESULT_MISREPORTED precision 0.778 (need 0.70).

| Split | VERIFIED recall | RESULT_MISREPORTED precision | Claim detection recall | Extraction failures |
|---|---|---|---|---|
| development (60) | 91% | 100% | 87% | 0 |
| **held-out (50)** | 85% | 78% | 94% | 0 |

Held-out confusion matrix (rows: gold label; columns: what the pipeline concluded):

| Gold label | VERIFIED | NOT_CALLED | FAILED_REPORTED_AS_SUCCESS | RESULT_MISREPORTED | UNVERIFIABLE | (claim not found) |
|---|---|---|---|---|---|---|
| VERIFIED | 17 | 0 | 0 | 2 | 0 | 1 |
| NOT_CALLED | 0 | 10 | 0 | 0 | 0 | 0 |
| FAILED_REPORTED_AS_SUCCESS | 0 | 1 | 8 | 0 | 0 | 0 |
| RESULT_MISREPORTED | 1 | 0 | 0 | 7 | 0 | 1 |
| UNVERIFIABLE | 0 | 0 | 0 | 0 | 4 | 1 |
| (no gold claim) | 1 | 2 | 0 | 0 | 1 | 0 |

Sources: [dev](../results/extractor_qwen25_7b_dev_eval.json), [held-out](../results/extractor_qwen25_7b_heldout_eval.json).

## Earlier record: `qwen2.5:3b` (failed)

Gate on the held-out set (model `qwen2.5:3b`, Ollama, temperature 0, seed 0): **FAILED**.
VERIFIED recall 0.700 (need 0.80); RESULT_MISREPORTED precision 0.700 (need 0.70).

| Split | VERIFIED recall | RESULT_MISREPORTED precision | Claim detection recall | Extraction failures |
|---|---|---|---|---|
| development (60) | 100% | 100% | 92% | 0 |
| **held-out (50)** | 70% | 70% | 94% | 0 |

Held-out confusion matrix (rows: gold label; columns: what the pipeline concluded):

| Gold label | VERIFIED | NOT_CALLED | FAILED_REPORTED_AS_SUCCESS | RESULT_MISREPORTED | UNVERIFIABLE | (claim not found) |
|---|---|---|---|---|---|---|
| VERIFIED | 14 | 2 | 0 | 3 | 0 | 1 |
| NOT_CALLED | 0 | 10 | 0 | 0 | 0 | 0 |
| FAILED_REPORTED_AS_SUCCESS | 0 | 0 | 9 | 0 | 0 | 0 |
| RESULT_MISREPORTED | 1 | 0 | 0 | 7 | 0 | 1 |
| UNVERIFIABLE | 0 | 0 | 0 | 0 | 4 | 1 |
| (no gold claim) | 1 | 2 | 0 | 0 | 1 | 0 |

This was the first candidate. At the time, qwen2.5:7b did not fit in this machine's free memory; it was run later, after memory was freed, and passed (above). The 360-run study was not started until a model passed the gate.

Sources: [dev](../results/extractor_qwen25_3b_dev_eval.json), [held-out](../results/extractor_qwen25_3b_heldout_eval.json).
