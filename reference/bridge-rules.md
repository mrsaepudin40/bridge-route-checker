# Bridge route rules

How a bridge quote snapshot is scored: the schema, the flag
weights, the hard blockers, and the verdict bands. The checker
(`scripts/check.py`) implements exactly these rules.

## Snapshot schema

One JSON object. Required: `token`, `from_chain`, `to_chain`,
`bridge`, `amount_usd`, `min_received_usd`, `eta_minutes`,
`dest_address_matches`, `bridge_paused`,
`amount_below_minimum`. Everything else is optional, but a
missing cost fact scores as no flag — never as cheap — and is
listed in the report under `unknown_costs`.

Total cost is computed as:

```
total_cost_usd = bridge_fee_usd + source_gas_usd + dest_gas_usd
                 + (slippage_pct / 100 * amount_usd)
total_cost_pct = total_cost_usd / amount_usd * 100
received_pct   = min_received_usd / amount_usd * 100
```

A `null` cost part counts as 0 in that sum — the score never
pretends an unknown fee is cheap. Verify every part listed in
`unknown_costs` before bridging.

| Field | Type | Meaning |
| --- | --- | --- |
| `token` | string | Token symbol, e.g. `USDC` |
| `from_chain` | string | Source chain, e.g. `Sepolia` |
| `to_chain` | string | Destination chain, e.g. `Hadrian` |
| `bridge` | string | Bridge name as shown in the quote, e.g. `CCTP` |
| `bridge_type` | string | `official`, `third-party`, or `unknown` (default `unknown`) |
| `urgency` | string | `urgent`, `normal`, or `flexible` (default `normal`) |
| `as_of` | string | Date the snapshot was taken, e.g. `2026-12-02` |
| `amount_usd` | number | Value being bridged, in USD (> 0) |
| `bridge_fee_usd` | number (>= 0) or `null` | The bridge's own fee |
| `source_gas_usd` | number (>= 0) or `null` | Gas on the source chain |
| `dest_gas_usd` | number (>= 0) or `null` | Gas on the destination chain |
| `slippage_pct` | number (0–100) or `null` | Quoted slippage, in percent |
| `min_received_usd` | number | Minimum the bridge guarantees you receive |
| `eta_minutes` | number (>= 0) | Estimated arrival time, in minutes |
| `dest_address_matches` | boolean | `true` only when the quote's destination is exactly the intended wallet |
| `bridge_paused` | boolean | `true` when the bridge shows paused or maintenance |
| `amount_below_minimum` | boolean | `true` when the amount is below the bridge minimum |

## Hard blockers

Any one of these ends the check at DO NOT BRIDGE, whatever the score:

1. **Destination address mismatch** — `dest_address_matches`
   is `false`. The funds would land in the wrong wallet.
2. **Bridge paused** — `bridge_paused` is `true`. Funds sent
   now can get stuck until the bridge resumes.
3. **Amount below minimum** — `amount_below_minimum` is
   `true`. Funds below the minimum can be lost or stuck.
4. **Cost eats the amount** — `total_cost_pct > 20`. The fees,
   gas, and slippage destroy over a fifth of the value being
   moved.

## Flag weights

Score is 0–100 (higher = riskier), capped at 100. Weights add up.

| Weight | Flag | Condition |
| --- | --- | --- |
| +30 | `cost_over_10pct` | total cost over 10% of the amount |
| +20 | `cost_over_5pct` | total cost over 5% of the amount |
| +10 | `cost_over_2pct` | total cost over 2% of the amount |
| +10 | `slippage_over_1pct` | slippage over 1% |
| +5 | `slippage_over_0.5pct` | slippage over 0.5% |
| +15 | `unknown_bridge` | bridge type is unknown |
| +10 | `third_party_bridge` | third-party bridge, not the official route |
| +10 | `eta_over_120min` | ETA over 2 hours |
| +15 | `eta_urgent_over_30min` | urgent transfer but ETA over 30 minutes |
| +20 | `received_under_90pct` | minimum received under 90% of the amount |
| +10 | `received_under_95pct` | minimum received under 95% of the amount |

Green flags (no weight, shown for what checked out): total
cost 1% or less; official bridge; ETA 15 minutes or less;
zero slippage; minimum received 99% or more.

## Verdict bands

| Score | Verdict | Meaning |
| --- | --- | --- |
| 0–19 | BRIDGE NOW | Route looks fair — total cost is low and nothing is flagged |
| 20–49 | WAIT / COMPARE ROUTES | Real cost or route risk — compare another bridge or wait for a cheaper window |
| 50–100 | DO NOT BRIDGE | Do not bridge on this route — the cost eats the amount or the route is unsafe |
| any hard blocker | DO NOT BRIDGE | Regardless of score |

## Worked examples

- **SAFECOIN bridge** (sample-bridge-safe): $100 USDC,
  Sepolia to Hadrian via CCTP, official, no fee, $0.30 +
  $0.05 gas, no slippage, $99.60 minimum received, 15
  minutes — total cost $0.35 (0.35%), no flags, **0/100,
  BRIDGE NOW**.
- **RISKYCOIN bridge** (sample-bridge-risky): $50 USDC, BSC
  to Base via a third-party bridge, $1.50 fee, $0.60 + $0.25
  gas, 0.6% slippage, $46.50 minimum received, 25 minutes —
  total cost $2.65 (5.3%): +20 cost, +10 third-party, +5
  slippage, +10 received under 95% — **45/100,
  WAIT / COMPARE ROUTES**.
- **DANGERCOIN bridge** (sample-bridge-danger): $10 USDC,
  Ethereum to Solana via an unknown bridge, $1.00 fee, $2.50
  + $0.80 gas, 2% slippage, $5.00 minimum received, 180
  minutes, urgent, destination mismatched, amount below the
  minimum — total cost $4.50 (45%): +30 cost, +10 slippage,
  +15 unknown bridge, +10 slow ETA, +15 urgent ETA, +20
  received under 90% — capped at **100/100,
  DO NOT BRIDGE**, with 3 hard blockers.
