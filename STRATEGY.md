# Strategy notes — pumpfun-replay-dec13

## Guardrails (from kit competition.yaml, verified 2026-12-13)

- 10 SOL paper capital, max 5 open positions, buy cap 1% of real quote
  reserves per reply, latency 2 slots, max 16 orders per batch.
- Fees: 95 + 30 bps curve fees, 5,000 + 100,000 lamport tx fee per order,
  200 bps of orders fail (tx fee still paid).
- Minimum bar: round trip of at least 0.01 SOL on at least 20 coins and
  max drawdown at most 50%. Only net PnL above 0 SOL qualifies for a place.

## Design

Selection first, sizing small, exits mechanical:

- Tier A (main): age at most 40 slots, at least 6 distinct buyers, zero
  sells, real reserves 1.5–25 SOL, price at most 1.3x launch, creator buy
  at most 1.5 SOL and creator never sold, top buyer at most 45% of buy
  flow. Stake min(95% of size cap, 0.04 SOL), never below 0.011 SOL.
- Filler B/C: only when distinct traded coins fall behind a pace of
  22 coins per 45,000 slots (buffer above the 20-coin bar inside a 6h
  window). B: age at most 120, at least 5 buyers, at most 1 sell, real
  at least 1.2 SOL, stake at most 0.012 SOL. C (deeper shortfall):
  age at most 400, at least 3 buyers, real at least 1.1 SOL, stake
  0.011 SOL. Creator-sold coins are never entered.
- Exits: stop −6%, take profit +30%, trailing 8% after +20% peak,
  creator-sell exit, 40-slot stale exit, 250-slot time stop.
  Buy slippage cap 2,000 bps (do not chase); sell slippage wide open
  so exits always fill.
- A rejected/failed buy frees the coin for reconsideration; a coin is
  otherwise never rebought.

## What did not work locally (dev dataset, approximate replay)

- A momentum tier buying already-pumped coins (real reserves above
  8–20 SOL, price 1.5–4x) lost about 0.5–1.1 SOL over the dev window.
- Pyramiding adds on winners raised the full-window number but made
  three of four 6h slices worse; left out.
- Loosening tier A (4 buyers, or price up to 1.6x, or allowing sells)
  consistently hurt: selection really is the bottleneck.

## Local evidence (approximate harness, float math, no failed-tx draw)

Official grade-local could not run on this machine (no Docker, no
Python 3.13 on PATH), so the shipped main.py was driven directly over
the kit dev dataset (128,058 events, 24h sampled window) with latency,
fees, size cap and self-impact modelled:

- Full dev window, run twice, identical: net PnL +0.0734 SOL,
  37 coins, 37 round trips, 74 trades, top-3 coins +0.0696 SOL.
- Four 6h slices: +0.0210 (24 coins), −0.0084 (25), +0.0428 (25),
  −0.0161 (21). The 20-coin guardrail was met in every slice.
- Synthetic hello/batch/orders stream, run twice byte-identical:
  crowd-confirmation buy at 95% of cap, hold, creator-sell exit.

Concentration warning: most of the profit comes from the top 3 coins,
so a single 6h final window can plausibly finish below zero; the
filler sleeve exists to keep the guardrail, not to make money.

## Iteration 2 ideas

- Run official grade-local + stress where Docker/Python 3.13 exists and
  compare against the approximate replay (failed-tx draw, exact fills).
- Velocity feature for tier A (buyers per slot, reserve growth rate)
  instead of raw buyer count.
- Sell-pressure exit (recent sell flow exceeding buy flow) versus the
  current price-only exits, tested slice by slice.
- Pace buffer re-check if the final window's sampling differs.
