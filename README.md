[![make.fun · u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899)
[![rank](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/ages1982/makefun-pump-sprint-dec25-20261225/rank.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899)
[![reward](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/ages1982/makefun-pump-sprint-dec25-20261225/reward.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899)

# Dec 25 Pump Sprint: Tiny Tickets, Proven Flow, Quick Banking

A deterministic paper-trading bot for make.fun's pumpfun-replay/v2 harness. It reads one `hello` line, then one `batch` per slot, and answers every batch with `orders` for that slot. Paper money only: no wallet, no network, no randomness, no wall clock, so the same stream always produces byte-identical orders.

This sprint's early board is all below zero, so the edge is losing less: tiny 0.03 SOL tickets, entries only on young coins with proven broad demand (12+ distinct non-creator buyers, 4+ SOL buy flow with sells under 15%, recent flow still buy-dominated, creator never sold, price 1.6x-2.8x creation), and mechanical exits -- 5% stop, 25% take-profit, trailing stop armed at +12% giving back 5%, creator-sell / liquidity-collapse exit, 500-slot time cap, full flatten late in the 6h window. Filters relax in timed steps only if too few coins have traded, keeping the 20-coin guardrail reachable.

## Run it

```sh
python3 main.py
```
