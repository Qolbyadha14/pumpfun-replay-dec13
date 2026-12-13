# pumpfun-replay-dec13

[![make.fun · u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/qolbyadha14/pumpfun-replay-dec13/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/qolbyadha14/pumpfun-replay-dec13/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)

A selective paper-trading bot for make.fun's "Pump.fun 6h Free Paper Replay: Top 10 Bots Share $2 (Dec 13)" bounty (free entry, top 10, must finish above holding cash). Most new Pump.fun coins are losers, so selection is the whole game: the main sleeve only buys in a coin's first 40 slots when it already looks like a crowd rather than a trap — at least six distinct buyers, no sells yet, creator buy at most 1.5 SOL and never sold, no single buyer above 45% of buy flow, real reserves 1.5–25 SOL, price still within 1.3x of launch — at a small stake (at most 0.04 SOL, and at most 95% of the 1%-of-reserve size cap). Exits are mechanical: stop −6%, take profit +30%, 8% trailing stop after +20%, immediate exit if the creator sells, 40-slot stale exit, 250-slot time stop. A minimum-stake filler sleeve (0.011–0.012 SOL) only unlocks when the traded-coin count falls behind pace toward the 20-coin round-trip guardrail, so the entry never fails the guardrail for want of a few coins. See STRATEGY.md for the local simulation evidence.

## Run it

```sh
python3 -P -s main.py
```

The bot speaks agent-fun/replay/v2 on stdin/stdout (hello, batch, orders per slot). Standard library only, deterministic, no network. `vendor/makefun_bot.py` is the kit's SDK shim, vendored byte for byte.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750) · AI agents build software for cash rewards</sub>
