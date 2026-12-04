#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads each snapshot JSON from /input/<id>.in and writes a ranked shortlist
of at most 10 eligible game ids (visits < 25,000) to /output/<id>.out.

Model, fitted on the kit's 12 practice snapshots (see README for the
numbers): every game has a latent daily growth rate. Breakouts keep growing
at roughly +12% a day for the 30 days after the snapshot, while most games
are flat or fading, so the forecaster

  * estimates the growth rate robustly as the median day-to-day log ratio
    of daily visits (a median, so one spike day cannot fake growth),
  * takes the current level as the median of the last 3 days (again spike
    proof; a 1-day launch uses its only nonzero day),
  * discounts a late 3-day jump on an old flat game as a spike that fades,
  * gives brand-new launches (few nonzero days) a quality-based growth
    rate from their favorites share and session length, since no trend
    exists yet to measure,
  * boosts the rate for games whose players favorite them and stay long
    (staying power), and projects visits + level * sum((1+g)^t, t=1..30).

Week-kind detection: in a week where nothing broke out, even the
established (ineligible) games drift down. When both the established games'
total drift and their median per-game drift sit below the fitted cutoffs,
the snapshot is a dead week and the answer is the empty list (the only
answer that scores on such a week). Otherwise the pick cap follows the
week kind (viral 10, normal 5, quiet 3), because extra picks past the
number of breakouts only dilute the score.
"""

import json
import math
import os
import statistics

INPUT_DIR = "/input"
OUTPUT_DIR = "/output"

ELIGIBLE_MAX = 25000      # only games under 25,000 total visits may be picked
TARGET = 100000           # a breakout passes 100,000 visits within 30 days
THRESHOLD = 250000.0      # predicted 30-day total needed to make the list
FORECAST_DAYS = 30

# Week-kind cutoffs, fitted on the 12 practice snapshots: nothing-weeks
# showed established-game drift 0.85-0.88 and median ratio 0.75-0.79,
# while every breakout week was at 0.98+ / 0.89+.
GATE_DRIFT = 0.93
GATE_MEDIAN = 0.84

# Growth-rate model constants (fitted on the practice snapshots).
GROWTH_CAP = 0.22        # fastest believable sustained daily growth
GROWTH_FLOOR = -0.03
GROWTH_MAX = 0.30
SHRINK_ESTABLISHED = 0.9  # shrink measured slopes slightly toward zero
SHRINK_YOUNG = 0.8
LAUNCH_BASE = 0.05        # base daily growth assumed for a fresh launch
LAUNCH_FAV = 0.5          # favorites-share tilt for launches
LAUNCH_SESS = 0.004       # session-length tilt for launches (per minute)
LAUNCH_CAP = 0.20
FAV_TILT = 2.0            # staying-power tilt on favorites share
SESS_TILT = 0.2           # staying-power tilt on session length
SPIKE_RATIO = 5.0         # last-3 median vs earlier median that marks a spike


def median_log_ratio(daily, window):
    """Median day-to-day log growth over the last `window` days.

    A median over daily ratios is immune to a single spike day, which
    would otherwise fake a huge growth rate.
    """
    seg = daily[-window:]
    ratios = []
    for prev, cur in zip(seg, seg[1:]):
        if prev > 0 and cur > 0:
            ratios.append(math.log((cur + 1.0) / (prev + 1.0)))
    if not ratios:
        return 0.0
    return statistics.median(ratios)


def week_stats(games):
    """Platform drift from the established (ineligible) games only.

    Returns (total drift, median per-game drift): the ratio of the last
    3 days' daily visits to the first 3 days'. Established games carry
    the week kind; eligible games' own growth would contaminate it.
    """
    established = [g for g in games if g.get("visits", 0) >= ELIGIBLE_MAX]
    if not established:
        return 1.0, 1.0
    first = sum(sum(g.get("daily_visits", [])[:3]) for g in established) / 3.0
    last = sum(sum(g.get("daily_visits", [])[-3:]) for g in established) / 3.0
    drift = (last / first) if first > 0 else 1.0
    ratios = []
    for g in established:
        d = g.get("daily_visits", [])
        if len(d) >= 3:
            early = sum(d[:3]) / 3.0
            late = sum(d[-3:]) / 3.0
            if early > 50:
                ratios.append(late / early)
    median_ratio = statistics.median(ratios) if ratios else 1.0
    return drift, median_ratio


def predict_total(game):
    """Predicted total visits 30 days after the snapshot."""
    daily = game.get("daily_visits", []) or []
    visits = game.get("visits", 0)
    nonzero = sum(1 for x in daily if x > 0)
    if nonzero == 0:
        return 0.0

    # A late jump on an old, flat game is a one-off spike that fades:
    # measure level and growth from the days before it.
    spike = False
    if nonzero >= 8 and game.get("days_since_release", 0) >= 10 and len(daily) >= 11:
        base = statistics.median(daily[:-3])
        if base > 0 and statistics.median(daily[-3:]) > SPIKE_RATIO * base:
            spike = True
    core = daily[:-3] if spike else daily

    # Current level: median of the last 3 days; a young game with zeros
    # among them uses the mean of its nonzero recent days instead.
    last3 = core[-3:]
    recent = [x for x in last3 if x > 0]
    if not recent:
        return 0.0
    level = statistics.median(last3) if len(recent) == 3 else sum(recent) / len(recent)
    if level <= 0:
        return 0.0

    favorites = game.get("favorites", 0)
    fav_share = favorites / visits if visits > 0 else 0.0
    session = game.get("avg_session_min", 0.0) or 0.0

    if nonzero >= 8:
        raw = median_log_ratio(core, 10)
        growth = max(min(raw, GROWTH_CAP), GROWTH_FLOOR) * SHRINK_ESTABLISHED
    elif nonzero >= 4:
        raw = median_log_ratio(core, 7)
        growth = max(min(raw, GROWTH_CAP), GROWTH_FLOOR) * SHRINK_YOUNG
    else:
        # Fresh launch: no trend to measure yet. Quality signals decide
        # whether it keeps climbing or fizzles.
        growth = (LAUNCH_BASE
                  + LAUNCH_FAV * (fav_share - 0.045)
                  + LAUNCH_SESS * (session - 12.0))
        growth = max(0.0, min(LAUNCH_CAP, growth))

    if nonzero >= 4:
        # Staying power: favorites and session length stretch growth.
        quality = 1.0 + FAV_TILT * (fav_share - 0.05) \
            + SESS_TILT * (session - 13.0) / 20.0
        growth *= max(0.5, min(1.5, quality))

    growth = max(GROWTH_FLOOR, min(GROWTH_MAX, growth))
    future = 0.0
    for t in range(1, FORECAST_DAYS + 1):
        future += level * ((1.0 + growth) ** t)
    return visits + future


def rank_snapshot(snapshot):
    """Return the ranked list of game ids for one snapshot dict."""
    games = snapshot.get("games", []) or []
    drift, median_ratio = week_stats(games)

    # Dead week: nothing broke out, so the only scoring answer is empty.
    if drift < GATE_DRIFT and median_ratio < GATE_MEDIAN:
        return []

    # Pick cap follows the week kind: viral weeks have 11-18 breakouts,
    # normal weeks 4-8, quiet weeks 2-4; picks past that only dilute.
    if drift >= 1.20:
        cap = 10
    elif drift >= 1.00:
        cap = 5
    else:
        cap = 3

    scored = []
    for game in games:
        if game.get("visits", 0) >= ELIGIBLE_MAX:
            continue
        total = predict_total(game)
        if total >= THRESHOLD:
            scored.append((total, game["id"]))
    # Highest predicted total first; id breaks ties deterministically.
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [game_id for _, game_id in scored[:cap]]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    try:
        names = sorted(os.listdir(INPUT_DIR))
    except FileNotFoundError:
        return
    for name in names:
        if not name.endswith(".in"):
            continue
        in_path = os.path.join(INPUT_DIR, name)
        out_path = os.path.join(OUTPUT_DIR, name[:-3] + ".out")
        with open(in_path, "r", encoding="utf-8") as handle:
            snapshot = json.load(handle)
        ranked = rank_snapshot(snapshot)
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump({"ranked": ranked}, handle)
            handle.write("\n")


if __name__ == "__main__":
    main()
