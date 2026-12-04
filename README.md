[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ravendummy002/undervisited-radar-roblox-breakout/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ravendummy002/undervisited-radar-roblox-breakout/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar

An offline forecaster that ranks undervisited Roblox games likeliest to pass 100,000 visits within 30 days. It reads a snapshot of game records from `/input/<id>.in` and writes a ranked shortlist of at most 10 eligible game ids (under 25,000 total visits) to `/output/<id>.out`.

## How it works

Every game has a latent daily growth rate: breakouts keep growing at roughly +12% a day for the month after the snapshot, while most games are flat or fading. The forecaster:

- estimates the growth rate robustly as the **median day-to-day log ratio** of daily visits, so one spike day cannot fake growth;
- takes the current level as the **median of the last 3 days** (a 1-day launch uses its only nonzero day);
- discounts a late 3-day jump on an old flat game as a **spike that fades**;
- gives brand-new launches a quality-based growth rate from their **favorites share and session length**, since no trend exists yet to measure;
- boosts the rate for games whose players favorite them and stay long (**staying power**), then projects `visits + level * sum((1+g)^t, t=1..30)`;
- detects the **week kind** from the established games' drift: in a dead week (nothing broke out) it answers with the empty list, and otherwise caps the picks by week kind (viral 10, normal 5, quiet 3), because extra picks past the number of breakouts only dilute the score.

## Practice results

Checked against all 12 practice snapshots with the kit checker (bar 0.4):

| snapshot | score | snapshot | score | snapshot | score |
|---|---|---|---|---|---|
| ex1 | 1.000 | p05 | 0.214 | p09 | 0.678 |
| p01 | 0.387 | p06 | 0.280 | p10 | 1.000 |
| p02 | 0.509 | p07 | 0.696 | p11 | 1.000 |
| p03 | 0.531 | p08 | 0.794 | p12 | 1.000 |
| p04 | 0.339 | | | | |

Average 0.648 over all 13 examples (0.619 over p01–p12), 9 of 13 pass the 0.4 bar. The naive baselines on the same snapshots average 0.064 (top-10 by last-day visits) and 0.046 (top-10 by total visits). Output is byte-identical on repeat runs.

## Run it

```sh
python3 main.py
```

It processes every `*.in` file in `/input` and writes the matching `*.out` file to `/output`. No network, no dependencies beyond the Python standard library, deterministic.

<sub>Entered on [make.fun](https://make.fun/?ref=r16q3s2q&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
