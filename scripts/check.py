#!/usr/bin/env python3
"""Bridge Route Checker — score a cross-chain bridge quote before sending.

Reads one bridge quote snapshot (JSON), scores the route risk
0-100, and writes a check report (JSON) with a BRIDGE NOW /
WAIT / COMPARE ROUTES / DO NOT BRIDGE verdict.

Standard library only. No network calls, no API key, no file reads
other than the input given on the command line.

Usage:
    python3 scripts/check.py --input quote.json --output report.json
"""

import argparse
import json
import sys

VERSION = "1.0.0"

# Verdict bands: (max score, verdict, meaning)
BANDS = [
    (19, "BRIDGE NOW",
     "Route looks fair — total cost is low and nothing is flagged"),
    (49, "WAIT / COMPARE ROUTES",
     "Real cost or route risk — compare another bridge or wait for a cheaper window"),
    (100, "DO NOT BRIDGE",
     "Do not bridge on this route — the cost eats the amount or the route is unsafe"),
]

FLAG_RULES = [
    # (flag, weight, condition, reason)
    ("cost_over_10pct", 30,
     lambda s: s["total_cost_pct"] > 10,
     "Total cost eats over 10% of the amount — the bridge is too expensive for this size"),
    ("cost_over_5pct", 20,
     lambda s: 5 < s["total_cost_pct"] <= 10,
     "Total cost eats over 5% of the amount"),
    ("cost_over_2pct", 10,
     lambda s: 2 < s["total_cost_pct"] <= 5,
     "Total cost eats over 2% of the amount"),
    ("slippage_over_1pct", 10,
     lambda s: s["slippage_pct"] is not None
     and s["slippage_pct"] > 1,
     "Slippage over 1% — the received amount can move against you"),
    ("slippage_over_0.5pct", 5,
     lambda s: s["slippage_pct"] is not None
     and 0.5 < s["slippage_pct"] <= 1,
     "Slippage over 0.5%"),
    ("unknown_bridge", 15,
     lambda s: s["bridge_type"] == "unknown",
     "Bridge type is unknown — the route is not a known official or third-party bridge"),
    ("third_party_bridge", 10,
     lambda s: s["bridge_type"] == "third-party",
     "Third-party bridge, not the token or chain's official route — extra trust needed"),
    ("eta_over_120min", 10,
     lambda s: s["eta_minutes"] > 120,
     "Estimated arrival over 2 hours — funds are out of reach for a long time"),
    ("eta_urgent_over_30min", 15,
     lambda s: s["urgency"] == "urgent"
     and s["eta_minutes"] > 30,
     "Urgent transfer but the route takes over 30 minutes"),
    ("received_under_90pct", 20,
     lambda s: s["received_pct"] is not None
     and s["received_pct"] < 90,
     "Minimum received is under 90% of the amount sent"),
    ("received_under_95pct", 10,
     lambda s: s["received_pct"] is not None
     and 90 <= s["received_pct"] < 95,
     "Minimum received is under 95% of the amount sent"),
]

GREEN_RULES = [
    ("cheap_route", lambda s: s["total_cost_pct"] <= 1,
     "Total cost is 1% or less of the amount — a cheap route"),
    ("official_bridge", lambda s: s["bridge_type"] == "official",
     "Official bridge route for this token or chain"),
    ("fast_eta", lambda s: s["eta_minutes"] <= 15,
     "Estimated arrival 15 minutes or less"),
    ("no_slippage", lambda s: s["slippage_pct"] == 0,
     "Zero slippage quoted"),
    ("received_near_full", lambda s: s["received_pct"] is not None
     and s["received_pct"] >= 99,
     "Minimum received is 99% or more of the amount sent"),
]


def fail(message):
    print("error: " + message, file=sys.stderr)
    sys.exit(2)


def check_blockers(s):
    """Return a list of hard blockers. Any one ends the check at DO NOT BRIDGE."""
    blockers = []
    if s["dest_address_matches"] is False:
        blockers.append({
            "id": "dest_address_mismatch",
            "reason": "Destination address does not match the intended wallet — "
                      "funds would land in the wrong wallet",
        })
    if s["bridge_paused"]:
        blockers.append({
            "id": "bridge_paused",
            "reason": "Bridge is paused or under maintenance — "
                      "funds sent now can get stuck",
        })
    if s["amount_below_minimum"]:
        blockers.append({
            "id": "amount_below_minimum",
            "reason": "Amount is below the bridge minimum — "
                      "funds can be lost or stuck",
        })
    if s["total_cost_pct"] > 20:
        blockers.append({
            "id": "cost_eats_amount",
            "reason": "Total cost eats over 20% of the amount — "
                      "bridging destroys the value being moved",
        })
    return blockers


def _money(value, field):
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        fail(field + " must be a number or null")
    if value < 0:
        fail(field + " must be >= 0")
    return float(value)


def _pct(value, field):
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        fail(field + " must be a number or null")
    if value < 0 or value > 100:
        fail(field + " must be between 0 and 100")
    return float(value)


def score_snapshot(data):
    if not isinstance(data, dict):
        fail("input must be a JSON object")
    for field in ("token", "from_chain", "to_chain", "bridge",
                  "amount_usd", "min_received_usd", "eta_minutes",
                  "dest_address_matches", "bridge_paused",
                  "amount_below_minimum"):
        if field not in data or data[field] is None:
            fail("missing required field: " + field)
    for field in ("dest_address_matches", "bridge_paused",
                  "amount_below_minimum"):
        if not isinstance(data[field], bool):
            fail(field + " must be true or false")
    amount = _money(data["amount_usd"], "amount_usd")
    if amount <= 0:
        fail("amount_usd must be > 0")
    min_received = _money(data["min_received_usd"], "min_received_usd")
    eta = data["eta_minutes"]
    if not isinstance(eta, (int, float)) or isinstance(eta, bool) \
            or eta < 0:
        fail("eta_minutes must be a number >= 0")

    bridge_type = data.get("bridge_type", "unknown")
    if bridge_type not in ("official", "third-party", "unknown"):
        fail('bridge_type must be "official", "third-party", or "unknown"')
    urgency = data.get("urgency", "normal")
    if urgency not in ("urgent", "normal", "flexible"):
        fail('urgency must be "urgent", "normal", or "flexible"')

    bridge_fee = _money(data.get("bridge_fee_usd"), "bridge_fee_usd")
    source_gas = _money(data.get("source_gas_usd"), "source_gas_usd")
    dest_gas = _money(data.get("dest_gas_usd"), "dest_gas_usd")
    slippage = _pct(data.get("slippage_pct"), "slippage_pct")

    unknown_costs = []
    for field in ("bridge_fee_usd", "source_gas_usd", "dest_gas_usd",
                  "slippage_pct"):
        if data.get(field) is None:
            unknown_costs.append(field)

    # Unknown cost parts count as 0 in the total: the score never
    # pretends an unknown fee is cheap, and unknown_costs lists
    # exactly which parts were not supplied.
    slippage_loss = (slippage / 100.0 * amount) if slippage is not None else 0.0
    total_cost_usd = ((bridge_fee or 0.0) + (source_gas or 0.0)
                      + (dest_gas or 0.0) + slippage_loss)
    total_cost_pct = total_cost_usd / amount * 100.0
    received_pct = min_received / amount * 100.0

    s = {
        "token": data["token"],
        "from_chain": data["from_chain"],
        "to_chain": data["to_chain"],
        "bridge": data["bridge"],
        "bridge_type": bridge_type,
        "urgency": urgency,
        "as_of": data.get("as_of"),
        "amount_usd": amount,
        "bridge_fee_usd": bridge_fee,
        "source_gas_usd": source_gas,
        "dest_gas_usd": dest_gas,
        "slippage_pct": slippage,
        "min_received_usd": min_received,
        "eta_minutes": eta,
        "dest_address_matches": data["dest_address_matches"],
        "bridge_paused": data["bridge_paused"],
        "amount_below_minimum": data["amount_below_minimum"],
        "total_cost_usd": round(total_cost_usd, 4),
        "total_cost_pct": round(total_cost_pct, 4),
        "received_pct": round(received_pct, 4),
        "unknown_costs": unknown_costs,
    }

    flags = []
    score = 0
    for flag_id, weight, cond, reason in FLAG_RULES:
        try:
            hit = bool(cond(s))
        except (TypeError, ValueError):
            hit = False
        if hit:
            flags.append({"id": flag_id, "weight": weight, "reason": reason})
            score += weight

    green = []
    for flag_id, cond, reason in GREEN_RULES:
        try:
            hit = bool(cond(s))
        except (TypeError, ValueError):
            hit = False
        if hit:
            green.append({"id": flag_id, "reason": reason})

    blockers = check_blockers(s)
    score = min(score, 100)

    verdict = None
    for max_score, name, meaning in BANDS:
        if score <= max_score:
            verdict, meaning_text = name, meaning
            break
    if blockers:
        verdict, meaning_text = ("DO NOT BRIDGE",
                                 "Hard blocker — the route is unsafe or the funds would not arrive as expected")

    report = {
        "skill": "bridge-route-checker",
        "version": VERSION,
        "token": s["token"],
        "from_chain": s["from_chain"],
        "to_chain": s["to_chain"],
        "bridge": s["bridge"],
        "bridge_type": s["bridge_type"],
        "urgency": s["urgency"],
        "as_of": s["as_of"],
        "amount_usd": s["amount_usd"],
        "bridge_fee_usd": s["bridge_fee_usd"],
        "source_gas_usd": s["source_gas_usd"],
        "dest_gas_usd": s["dest_gas_usd"],
        "slippage_pct": s["slippage_pct"],
        "min_received_usd": s["min_received_usd"],
        "eta_minutes": s["eta_minutes"],
        "total_cost_usd": s["total_cost_usd"],
        "total_cost_pct": s["total_cost_pct"],
        "received_pct": s["received_pct"],
        "unknown_costs": s["unknown_costs"],
        "risk_score": score,
        "verdict": verdict,
        "verdict_meaning": meaning_text,
        "hard_blockers": blockers,
        "flags": flags,
        "green_flags": green,
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Score a cross-chain bridge quote (0-100) with a "
                    "BRIDGE NOW / WAIT / COMPARE ROUTES / DO NOT BRIDGE verdict.")
    parser.add_argument("--input", required=True,
                        help="bridge quote snapshot JSON file")
    parser.add_argument("--output", required=True,
                        help="check report JSON file to write")
    args = parser.parse_args(argv)

    try:
        with open(args.input, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        fail("cannot read input: " + str(exc))

    report = score_snapshot(data)

    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")

    print("{token}: {from_chain} -> {to_chain} via {bridge}: "
          "{score}/100 — {verdict}".format(
              token=report["token"], from_chain=report["from_chain"],
              to_chain=report["to_chain"], bridge=report["bridge"],
              score=report["risk_score"], verdict=report["verdict"]))
    print("Amount: ${amount:.2f} — total cost: ${cost:.2f} ({pct}%) — "
          "min received: ${recv:.2f} — ETA: {eta} min".format(
              amount=report["amount_usd"], cost=report["total_cost_usd"],
              pct=report["total_cost_pct"],
              recv=report["min_received_usd"], eta=report["eta_minutes"]))
    for blocker in report["hard_blockers"]:
        print("HARD BLOCKER: " + blocker["reason"])
    for flag in report["flags"]:
        print("  +{weight} {reason}".format(
            weight=flag["weight"], reason=flag["reason"]))
    if report["unknown_costs"]:
        print("Unknown cost parts (counted as 0, verify before bridging): "
              + ", ".join(report["unknown_costs"]))
    print("Report written to " + args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
