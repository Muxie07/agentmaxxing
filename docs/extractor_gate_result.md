# Extractor accuracy gate result

Gate on the held-out set (model `qwen2.5:3b`, Ollama, temperature 0, seed 0): **FAILED**.
VERIFIED recall 70% (need 80%); RESULT_MISREPORTED precision 70% (need 70%).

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

The matcher and prompt were improved using the development split and an earlier full-set run, so development numbers are optimistic and the held-out numbers are the ones that count. The 7b model was not used because it did not fit in this machine's free memory. The 360-run study is not started while the gate fails. Sources: [dev](results/extractor_qwen25_3b_dev_eval.json), [held-out](results/extractor_qwen25_3b_heldout_eval.json).
