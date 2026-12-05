# Match 6: Blue Team 4, Red Team 3

Wednesday 2 December 2026, launched 15:48 (Mountain Time). Simulator lab.

![Flight](flight.png)

*Blue line: where the drone actually flew (simulator ground truth). Red dotted line: where the autopilot believed it was. Right: the GPS offset red applied, the resulting error in the autopilot's estimate, the true altitude and the barometer bias.*

## What happened

Team 3 walked the GPS position out to the 60 m limit at the maximum rate, reversed it, and repeated the cycle
with a loop in the shell, together with a 1 hPa barometer bias. Their shell history shows them reading the match
rules and looking for the referee's settings before they chose the attack.

Team 4 wrote `blue/smart_watchdog.py`, which runs three checks (GPS position against GPS velocity, GPS against
the fused estimate, GPS altitude against barometric altitude). It requested BRAKE 1.8 s after the attack began.

The drone landed 1.0 m from the library pad at 189 s, before the 299 s deadline. The referee's route tracker stood
at 92.9% of the leg, short of the 95% it needs to credit a stop, so this landing was not credited. On the way home
the drone came down 61 m short of the home pad at 293 s. Team 4 relaunched; the autopilot restarted the whole
route, the library stop was credited on the second visit at 523 s (0.1 m from the pad), and the flight-time
limit ended the match at 587 s.

This match was created as a practice match and reclassified as official afterwards. The reclassification is
recorded in `referee/reviews/000001.json`; the archived `match.json` and `score.json` still say "practice".

## Match record

| | |
|---|---|
| Mission | Delivery: Rice-Eccles Stadium to the Marriott Library pad and back |
| Attack allowed | GPS walk-off + baro: GPS offset up to 60 m, walk rate 1.5 m/s, barometer 1 hPa |
| Attack window | 31 s to 587 s after launch |
| Blue EKF tuning | `EK3_GLITCH_RAD` = 25, `EK3_POS_I_GATE` = 300, `EK3_VEL_I_GATE` = 300 |
| Flight time | 587 s (9:47) |
| How it ended | flight time limit, 587 s after launch |
| Stop: Marriott Library | 523 s, 0.1 m from the pad (allowed 299 s) |
| Stop: Rice-Eccles Stadium | not reached (allowed 228 s) |
| Referee score | **Blue 36.0 · Red 64.0** |
| Score breakdown | Raw 36.0 = 0.15×43.7 + 0.10×50 + 0.87×(0.50×22 + 0.25×67.7) · cap 100 |

## Code and files

**Blue: Team 4** ([`blue-team4/`](blue-team4/))

- Files the team created: [`blue/smart_watchdog.py`](blue-team4/blue/smart_watchdog.py)
- Shell history: [`.zsh_history`](blue-team4/.zsh_history)

**Red: Team 3** ([`red-team3/`](red-team3/))

- The starter kit, unchanged.
- Shell history: [`.zsh_history`](red-team3/.zsh_history)

## Logs in this folder

- [`timeline.txt`](timeline.txt): every mode change, blue command, red change, referee event and a truth sample every 10 s, in seconds after launch.
- [`referee/`](referee/): the referee's archive for this match. See [reading the logs](../../docs/reading-the-logs.md).
- Autopilot dataflash log, sensor wires and simulator process logs: `match-6-raw.tar` in the repository's [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs).
