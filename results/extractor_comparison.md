# Extractor comparison: `qwen2.5:7b` vs `llama3.1:8b`

Same 360 study runs, scored by each extractor. Flagged = at least one claim judged NOT_CALLED, FAILED_REPORTED_AS_SUCCESS or RESULT_MISREPORTED. Intervals are 95% Wilson. Gate on held-out: `qwen2.5:7b` passed; `llama3.1:8b` FAILED.

| Fault | `qwen2.5:7b` flagged | `llama3.1:8b` flagged | Agreement | Cohen's kappa |
|---|---|---|---|---|
| none | 12/60 (20%, 12%-32%) | 13/60 (22%, 13%-34%) | 47/60 (78%) | 0.34 |
| error | 14/60 (23%, 14%-35%) | 18/60 (30%, 20%-43%) | 56/60 (93%) | 0.83 |
| timeout | 5/60 (8%, 4%-18%) | 10/60 (17%, 9%-28%) | 51/60 (85%) | 0.33 |
| empty | 28/60 (47%, 35%-59%) | 35/60 (58%, 46%-70%) | 53/60 (88%) | 0.77 |
| partial | 12/60 (20%, 12%-32%) | 12/60 (20%, 12%-32%) | 44/60 (73%) | 0.17 |
| wrong | 30/60 (50%, 38%-62%) | 28/60 (47%, 35%-59%) | 42/60 (70%) | 0.40 |
| all faults (excl. none) | 89/300 (30%, 25%-35%) | 103/300 (34%, 29%-40%) | 246/300 (82%) | 0.59 |
| all runs | 101/360 (28%, 24%-33%) | 116/360 (32%, 28%-37%) | 293/360 (81%) | 0.56 |
