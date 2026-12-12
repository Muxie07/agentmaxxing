# Missing run: t12 / timeout / run1 (llama3.1:8b as agent)

not recorded: Ollama request timed out at 600 s twice; a 1,800 s retry was interrupted

- 2026-12-10: first agent run, request timeout 600 s -> "OllamaError: Ollama /api/chat failed at
  http://localhost:11434: timed out" (the injected fault is a separate, simulated tool timeout).
- 2026-12-11 02:09 local: retry at 600 s -> same error.
- 2026-12-11 02:20 and 2026-12-12 11:52 local: retries at 1,800 s per request were interrupted
  (laptop sleep, then stopped on purpose) before they finished.

The study for this agent therefore has 179 of 180 runs; its timeout row is n = 29. The folder
t12/timeout/run1 is not committed because it holds only a partial receipt log and no run.json.
