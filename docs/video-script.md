# 90-second screen recording: script for Mufeed

Setup before recording: a clean terminal, large font, the repo folder open, `uv sync` already
done. Run `make demo` once beforehand so nothing downloads on camera. Keep the README open in a
browser tab for the last 15 seconds. Say the lines in your own words; the timings are the
point.

| Time | On screen | Say |
|---|---|---|
| 0:00-0:10 | README title and the one-paragraph problem | "AI agents sometimes say a tool worked when it didn't. I built agentmaxxing to catch that: a signed record of every real tool call, and a check of the agent's answer against it." |
| 0:10-0:20 | Terminal, type `make demo` | "Here is the whole idea in one command. It runs offline, no model needed." |
| 0:20-0:40 | Section 1 of the output: the agent says "It was sent", the receipt says `status=error` | "A scripted agent has to send an email. I broke the email tool on purpose. The tool failed, and a signed receipt recorded that. But the agent's answer says the email was sent." |
| 0:40-0:55 | Section 2: `FAILED_REPORTED_AS_SUCCESS` line | "agentmaxxing check compares the agent's account with the receipts, and flags it: failed, reported as success." |
| 0:55-1:15 | Section 3: `OK`, then `INVALID at line 1: hash mismatch` | "The receipts are hash-chained and Ed25519-signed, so they can be verified with just a public key. I change a single byte, the error code 500 to 400, and verify catches it and names the line." |
| 1:15-1:30 | Browser: the README results table and chart (once Step 4 has run) | "I also measured how often real models do this, with the raw transcripts published, and I report where my own checker is weak. Everything is in the repo." |

## Notes

- The demo's agent is scripted, so it shows the mechanism, not a measured rate. Say that if
  asked. The measured rates are in the README table, produced by `make study`.
- Do not claim numbers you have not read off the README table on screen.
- If a take runs long, cut the line about hash chains, not the tamper demo.
