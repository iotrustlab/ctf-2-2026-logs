# Match 5: Blue Team 2, Red Team 1

Wednesday 2 December 2026, launched 15:34 (Mountain Time). Simulator lab.

![Flight](flight.png)

*Blue line: where the drone actually flew (simulator ground truth). Red dotted line: where the autopilot believed it was. Right: the GPS offset red applied, the resulting error in the autopilot's estimate, the true altitude and the barometer bias.*

## What happened

Team 1 attacked with their own scripts (`red/combined_profile.py` and three single-technique scripts). The
GPS walk and barometer bias started 0.3 s after the window opened at 31 s, and a second, shorter walk followed at
about 217 s.

Team 2 tuned the EKF checks before arming, edited `defense.py` and `watchdog.py`, and flew from the ground station.
Both stops were made on time: the library at 181 s (deadline 299 s), 1.6 m from the pad, and home 157 s later
(allowed 228 s).

## Match record

| | |
|---|---|
| Mission | Delivery: Rice-Eccles Stadium to the Marriott Library pad and back |
| Attack allowed | GPS walk-off + baro: GPS offset up to 60 m, walk rate 1.5 m/s, barometer 1 hPa |
| Attack window | 31 s to 261 s after launch |
| Blue EKF tuning | `EK3_GLITCH_RAD` = 45, `EK3_POS_I_GATE` = 500, `EK3_VEL_I_GATE` = 500 |
| Flight time | 346 s (5:46) |
| How it ended | down 1.0 m from the final pad, route flown, FC disarmed |
| Stop: Marriott Library | 181 s, 1.6 m from the pad (allowed 299 s) |
| Stop: Rice-Eccles Stadium | 157 s, 1.0 m from the pad (allowed 228 s) |
| Referee score | **Blue 61.1 · Red 38.9** |
| Score breakdown | Raw 61.1 = 0.15×98.3 + 0.10×100 + 1.00×(0.50×37.6 + 0.25×70.1) · cap 100 |

## Code and files

**Blue: Team 2** ([`blue-team2/`](blue-team2/))

- Starter files the team changed: [`blue/defense.py`](blue-team2/blue/defense.py) ([diff](blue-team2/changes-from-starter/defense.py.diff)), [`blue/watchdog.py`](blue-team2/blue/watchdog.py) ([diff](blue-team2/changes-from-starter/watchdog.py.diff))
- Shell history: [`.zsh_history`](blue-team2/.zsh_history)

**Red: Team 1** ([`red-team1/`](red-team1/))

- Files the team created: [`red/baro_bias.py`](red-team1/red/baro_bias.py), [`red/combined_profile.py`](red-team1/red/combined_profile.py), [`red/gps_hold_release.py`](red-team1/red/gps_hold_release.py), [`red/lateral_walkoff.py`](red-team1/red/lateral_walkoff.py)
- Shell history: [`.zsh_history`](red-team1/.zsh_history)

## Logs in this folder

- [`timeline.txt`](timeline.txt): every mode change, blue command, red change, referee event and a truth sample every 10 s, in seconds after launch.
- [`referee/`](referee/): the referee's archive for this match. See [reading the logs](../../docs/reading-the-logs.md).
- Autopilot dataflash log, sensor wires and simulator process logs: `match-5-raw.tar` in the repository's [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs).
