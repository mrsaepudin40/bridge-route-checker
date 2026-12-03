# Bridge Route Checker

[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python 3](https://img.shields.io/badge/python-3-blue)](scripts/check.py)
[![API key: not required](https://img.shields.io/badge/API%20key-not%20required-brightgreen)](reference/bridge-rules.md)

Check a cross-chain bridge quote before sending — total cost
(bridge fee, gas on both sides, slippage), minimum received,
ETA against urgency, route type, and destination match —
scored 0 to 100, with a **BRIDGE NOW**,
**WAIT / COMPARE ROUTES**, or **DO NOT BRIDGE** verdict.

No network calls. No API key. Python 3 standard library only.

## Quick start

```bash
python3 scripts/check.py --input quote.json --output report.json
```

Example output:

```
USDC: Ethereum -> Solana via MysteryBridge: 100/100 — DO NOT BRIDGE
Amount: $10.00 — total cost: $4.50 (45.0%) — min received: $5.00 — ETA: 180 min
HARD BLOCKER: Destination address does not match the intended wallet — funds would land in the wrong wallet
HARD BLOCKER: Amount is below the bridge minimum — funds can be lost or stuck
HARD BLOCKER: Total cost eats over 20% of the amount — bridging destroys the value being moved
```

## How it works

1. Gather the bridge facts (fee, gas on both sides, slippage,
   minimum received, ETA, route type, destination match) into
   one JSON snapshot — see `reference/bridge-rules.md` for the
   schema.
2. Run `scripts/check.py` on the snapshot. It scores the route
   cost and safety and writes a JSON report.
3. Read the verdict before any bridge: **BRIDGE NOW** (0–19),
   **WAIT / COMPARE ROUTES** (20–49), or **DO NOT BRIDGE**
   (50–100, or any hard blocker).

Hard blockers — any one ends the check at DO NOT BRIDGE:

- **Destination address mismatch** — the quote's destination
  is not the wallet you meant.
- **Bridge paused** — the bridge shows paused or maintenance.
- **Amount below minimum** — the amount is below the bridge's
  minimum.
- **Cost eats the amount** — total cost is over 20% of the
  amount.

## Examples

Three invented snapshots with verified reports, in `examples/`:

| Snapshot | Result |
| --- | --- |
| `sample-bridge-safe.json` | **0/100 — BRIDGE NOW** ($100 USDC Sepolia → Hadrian via CCTP, $0.35 total cost, $99.60 min received, 15 min) |
| `sample-bridge-risky.json` | **45/100 — WAIT / COMPARE ROUTES** ($50 USDC BSC → Base via third-party, $2.65 total cost, 5.3%, $46.50 min received) |
| `sample-bridge-danger.json` | **100/100 — DO NOT BRIDGE** ($10 USDC Ethereum → Solana via unknown bridge, $4.50 total cost, 45%, $5.00 min received, 180 min, 3 hard blockers) |

## Files

- `SKILL.md` — the full workflow for an agent using this skill.
- `scripts/check.py` — the checker (dependency-free Python 3).
- `reference/bridge-rules.md` — snapshot schema, flag weights,
  hard blockers, verdict bands, worked examples.
- `examples/` — three sample snapshots and their verified
  check reports.

## What it does NOT do

It never bridges, signs, approves, or pays anything. It never
fetches a bridge quote itself — the snapshot is gathered by
the agent from the bridge's own quote screen. A BRIDGE NOW
verdict is not a guarantee, and a DO NOT BRIDGE verdict is
not an instruction to use another route. Every bridge needs
the user's explicit instruction.

## License

MIT — see `LICENSE`.
