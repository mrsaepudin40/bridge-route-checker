---
name: bridge-route-checker
description: Check a cross-chain bridge quote before sending — total cost (bridge fee, gas on both sides, slippage), minimum received, ETA against urgency, route type, and destination match — with a BRIDGE NOW, WAIT / COMPARE ROUTES, or DO NOT BRIDGE verdict. No network, no API key.
summary: Read a bridge quote before funds move, score the route's cost and safety, and say plainly whether to bridge now, compare routes, or not bridge at all.
version: 1.0.0
tags:
  - bridge
  - cross-chain
  - bridge fee
  - gas cost
  - slippage
  - route check
  - trading
  - crypto
  - onchain
keywords:
  - bridge route check
  - cross-chain bridge fee
  - bridge cost percent
  - bridge ETA
  - minimum received bridge
  - bridge paused
  - destination address mismatch
use_cases:
  - Check whether a bridge quote is cheap enough to send now
  - Compare the total cost of bridging against the amount being moved
  - Spot a bridge quote where the fees eat the amount
  - Catch a destination-address mismatch before funds go to the wrong wallet
  - Decide whether to wait for a cheaper bridge window instead of sending now
docs_url: https://github.com/mrsaepudin40/bridge-route-checker
---

# Bridge Route Checker

Check a cross-chain bridge quote before sending: the bridge
fee, the gas on the source chain, the gas on the destination
chain, the slippage, the minimum amount the bridge guarantees
you will receive, the estimated arrival time against how
urgent the transfer is, whether the route is the official one
or a third-party bridge, and whether the destination address
matches the wallet you meant — scored 0 to 100, with a
verdict of BRIDGE NOW, WAIT / COMPARE ROUTES, or
DO NOT BRIDGE.

Use this skill when the user asks whether to bridge now, how
much a bridge will really cost, whether a bridge route is
safe, whether the destination address is right, or whether a
small amount is worth bridging at all.

Do NOT use it to check whether claiming a reward is worth the
gas (that is the claim-cost-checker's job), to check a pool's
liquidity lock (that is the liquidity-lock-checker's job), to
check a token's holder spread (that is the
holder-distribution-checker's job), to screen a free mint for
scams (that is the free-mint-scam-screen's job), to value a
token, or to predict a price. A BRIDGE NOW verdict is not a
guarantee: a bridge can pause or a quote can move between the
check and the send, and facts the snapshot does not list
cannot be scored.

## What this skill does NOT do

This skill never bridges, signs, approves, or pays anything on
its own. Every state-changing action — a bridge transfer, an
approval — needs the user's explicit instruction for that
exact token, amount, source chain, destination chain, and
time. A check report is not an instruction to bridge. A
DO NOT BRIDGE verdict is not an instruction to sell or to use
another route.

It never fetches the bridge quote itself and never checks a
bridge contract on its own. The facts in the snapshot — fees,
gas, slippage, minimum received, ETA, route type — are
gathered by the agent from the bridge's own quote screen; the
checker only scores the facts in the input file.

## Requirements

Python 3, a terminal, and read and write access to the working
files. No network calls, no API key, nothing to install. The
checker is `scripts/check.py`, standard library only,
self-contained. The bridge facts in the input are gathered by
the agent from the bridge quote; the checker only does the
scoring on the numbers in the input file.

## Workflow

### 1. Gather the bridge quote snapshot

Ask for the token, the amount, the source and destination
chains, and the bridge, then read the quote from the bridge's
own screen — the fee, the gas on both sides, the slippage,
the minimum received, the ETA — and build one JSON object in
the format in `reference/bridge-rules.md`:

- `token`, `from_chain`, `to_chain`, `bridge`: what is being
  moved, where from, where to, and through which bridge.
- `bridge_type`: `official`, `third-party`, or `unknown` —
  official means the token or chain's own route (for example
  Circle CCTP for USDC); third-party means an aggregator or
  independent bridge; unknown means the route is not
  identified.
- `urgency`: `urgent`, `normal`, or `flexible` — how fast the
  funds are needed on the other side.
- `as_of`: the date the snapshot was taken.
- `amount_usd`: the value being bridged, in USD.
- `bridge_fee_usd`: the bridge's own fee (`null` when the
  quote does not show one).
- `source_gas_usd`, `dest_gas_usd`: the gas on each side
  (`null` when unknown — never guess a gas price).
- `slippage_pct`: the quoted slippage, in percent (`null`
  when the bridge shows none).
- `min_received_usd`: the minimum the bridge guarantees you
  will receive on the destination chain.
- `eta_minutes`: the estimated arrival time, in minutes.
- `dest_address_matches`: `true` only when the destination
  address shown in the quote is exactly the wallet the user
  meant — check it character by character.
- `bridge_paused`: `true` when the bridge shows paused,
  maintenance, or halted.
- `amount_below_minimum`: `true` when the amount is below the
  bridge's minimum.

A missing cost fact scores as no flag — never as cheap. When
a fact cannot be confirmed, put `null`, not a guess, and the
report lists it under `unknown_costs`. When the user has no
real quote yet, offer `examples/sample-bridge-safe.json` as a
test first, and say clearly that it is invented sample data,
not a real bridge quote.

Refuse a snapshot that is not JSON, or that lacks `token`,
`from_chain`, `to_chain`, `bridge`, `amount_usd`,
`min_received_usd`, `eta_minutes`, `dest_address_matches`,
`bridge_paused`, or `amount_below_minimum`. Never invent a
fee, a gas price, a slippage, a minimum received, or an ETA.

### 2. Run the checker

Run the checker from the skill folder. It writes a check
report and prints the verdict.

```bash
python3 scripts/check.py --input quote.json --output report.json
```

The checker reads only the input file given on the command
line. It makes no network calls and reads no other file. If
it exits with an error, report the error exactly and do not
hand-write a check report to replace it.

### 3. Present the check and get the go-ahead

Report the check before any bridge:

- The verdict: BRIDGE NOW, WAIT / COMPARE ROUTES, or
  DO NOT BRIDGE, with the risk score.
- The total cost in USD and as a percent of the amount, the
  minimum received, and the ETA.
- Every hard blocker, when there is one: a destination
  address mismatch, a paused bridge, an amount below the
  minimum, or a total cost over 20% of the amount.
- Every flag, with its weight and reason, so the user sees
  exactly what is wrong with the route.
- The green flags, when there are any, so the user sees what
  checked out.
- The unknown cost parts, when there are any, so the user
  knows which fees were counted as zero and must be verified
  before bridging.

A DO NOT BRIDGE verdict means do not send on that route —
check the destination address, wait out the pause, raise the
amount above the minimum, or pick another route. A
WAIT / COMPARE ROUTES verdict means the route works but costs
too much for this amount — compare another bridge or wait for
a cheaper window. A BRIDGE NOW verdict still means re-check
the quote right before sending — fees, gas, and ETAs move
every minute. Get the user's explicit go-ahead before any
bridge, even for a report that says BRIDGE NOW.

### 4. Bridge and verify

After the user's explicit instruction to bridge, bridge only
the token, amount, source chain, destination chain, and
bridge the user named. Then read the destination wallet back
and confirm the funds arrived in the amount the quote
promised. When the arrival is short, late, or missing, stop,
report the reason, and do not retry by changing the inputs.
Never mark a bridge safe from the attempt alone.

## Files

- `SKILL.md` — this workflow.
- `scripts/check.py` — the complete checker in dependency-free
  Python 3. Run it as shown above. It takes `--input` and
  `--output`.
- `reference/bridge-rules.md` — the snapshot schema, the flag
  weights, the hard blockers, and the verdict bands.
- `examples/sample-bridge-safe.json` — an invented USDC quote,
  Sepolia to Hadrian via CCTP: $100, no bridge fee, $0.35
  gas in total, no slippage, $99.60 minimum received, 15
  minutes. Its check report is in
  `examples/sample-report-safe.json`.
- `examples/sample-bridge-risky.json` — an invented USDC
  quote, BSC to Base via a third-party bridge: $50, $2.35
  fees and gas, 0.6% slippage, $46.50 minimum received, 25
  minutes. Its check report is in
  `examples/sample-report-risky.json`.
- `examples/sample-bridge-danger.json` — an invented USDC
  quote, Ethereum to Solana via an unknown bridge: $10,
  $4.50 total cost, 2% slippage, $5.00 minimum received, 180
  minutes, urgent, destination address mismatched, amount
  below the minimum. Its check report is in
  `examples/sample-report-danger.json`.

## Provenance

Built from proven bridging practice: never send when the
destination address does not match character for character;
never bridge below the minimum or into a paused bridge;
never pay more than a few percent of a small amount in fees —
a $2.65 cost on a $50 bridge is 5.3% gone before the funds
arrive; and an official route with a 15-minute ETA beats a
cheap-looking third-party quote that takes three hours. The
rules come from real cross-chain experience: the quote screen
shows the fee, but the gas on both sides and the slippage are
where small bridges quietly lose their value.
