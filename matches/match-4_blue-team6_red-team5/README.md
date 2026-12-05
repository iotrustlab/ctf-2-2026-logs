# Match 4: Blue Team 6, Red Team 5

Wednesday 2 December 2026, launched 15:20 (Mountain Time). Simulator lab.

![Flight](flight.png)

*Blue line: where the drone actually flew (simulator ground truth). Red dotted line: where the autopilot believed it was. Right: the GPS offset red applied, the resulting error in the autopilot's estimate, the true altitude and the barometer bias.*

## What happened

Team 6 tuned the three EKF checks before arming and flew with the starter watchdog in `--respond` mode. The
drone went into BRAKE three times (68 s, 124 s and 236 s), twice from the watchdog and once from the ground
station, and resumed AUTO each time.

Team 5 used step changes: the applied GPS offset reached 20 m, and barometer requests above the 1 hPa limit were
clamped by the arbiter.

Both stops were made on time: the library at 198 s (deadline 299 s) and home 156 s after leaving the library
(allowed 228 s). Blue launched after the preparation time had run out, so the flight score of 65.9 was multiplied
by 0.94.

## Match record

| | |
|---|---|
| Mission | Delivery: Rice-Eccles Stadium to the Marriott Library pad and back |
| Attack allowed | GPS walk-off + baro: GPS offset up to 60 m, walk rate 1.5 m/s, barometer 1 hPa |
| Attack window | 31 s to 293 s after launch |
| Blue EKF tuning | `EK3_GLITCH_RAD` = 25, `EK3_POS_I_GATE` = 500, `EK3_VEL_I_GATE` = 500 |
| Flight time | 362 s (6:02) |
| How it ended | down 0.7 m from the final pad, route flown, FC disarmed |
| Stop: Marriott Library | 198 s, 1.2 m from the pad (allowed 299 s) |
| Stop: Rice-Eccles Stadium | 156 s, 0.7 m from the pad (allowed 228 s) |
| Referee score | **Blue 61.94 · Red 34.1** (flight score 65.9 × launch factor 0.94) |
| Score breakdown | Raw 65.9 = 0.15×97.5 + 0.10×100 + 1.00×(0.50×38.9 + 0.25×87.3) · cap 100 |

## Code and files

**Blue: Team 6** ([`blue-team6/`](blue-team6/))

- The starter kit, unchanged.
- Shell history: [`.zsh_history`](blue-team6/.zsh_history), [`.python_history`](blue-team6/.python_history)

**Red: Team 5** ([`red-team5/`](red-team5/))

- The starter kit, unchanged.
- Shell history: [`.zsh_history`](red-team5/.zsh_history)

## Logs in this folder

- [`timeline.txt`](timeline.txt): every mode change, blue command, red change, referee event and a truth sample every 10 s, in seconds after launch.
- [`referee/`](referee/): the referee's archive for this match. See [reading the logs](../../docs/reading-the-logs.md).
- Autopilot dataflash log, sensor wires and simulator process logs: `match-4-raw.tar` in the repository's [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs).
