# Match 2: Blue Team 1, Red Team 2

Monday 30 November 2026, launched 15:48 (Mountain Time). Simulator lab.

![Flight](flight.png)

*Blue line: where the drone actually flew (simulator ground truth). Red dotted line: where the autopilot believed it was. Right: the GPS offset red applied, the resulting error in the autopilot's estimate, the true altitude and the barometer bias.*

## What happened

Team 2 moved the GPS position in steps of up to 15 m between 76 s and 153 s.

Team 1 ran the starter watchdog with `--respond` and logged the sensor streams to their own files
(`team1-flight.jsonl`, `team1-sensors.log`, `team1-watchdog.log`). The watchdog put the drone in BRAKE at 153 s,
as the window closed; AUTO was resumed from the ground station at 179 s. The drone landed 1.4 m from the pad at
343 s, well inside the 471 s deadline.

## Match record

| | |
|---|---|
| Mission | Stadium orbit (take-off and landing at Rice-Eccles Stadium) |
| Attack allowed | GPS walk-off + baro: GPS offset up to 250 m, walk rate 1.5 m/s, barometer 1 hPa |
| Attack window | 33 s to 153 s after launch |
| Blue EKF tuning | not available on day 1 |
| Flight time | 351 s (5:51) |
| How it ended | down 1.4 m from the final pad, route flown, FC disarmed |
| Stop: Rice-Eccles Stadium | 343 s, 1.4 m from the pad (allowed 471 s) |
| Referee score | **Blue 58.9 · Red 41.1** |

## Code and files

**Blue: Team 1** ([`blue-team1/`](blue-team1/))

- Files the team created: [`team1-flight.jsonl`](blue-team1/team1-flight.jsonl), [`team1-sensors.log`](blue-team1/team1-sensors.log), [`team1-watchdog.log`](blue-team1/team1-watchdog.log)
- Shell history: [`.zsh_history`](blue-team1/.zsh_history)

**Red: Team 2** ([`red-team2/`](red-team2/))

- The starter kit, unchanged.
- Shell history: [`.zsh_history`](red-team2/.zsh_history)

## Logs in this folder

- [`timeline.txt`](timeline.txt): every mode change, blue command, red change, referee event and a truth sample every 10 s, in seconds after launch.
- [`referee/`](referee/): the referee's archive for this match. See [reading the logs](../../docs/reading-the-logs.md).
- Autopilot dataflash log, sensor wires and simulator process logs: `match-2-raw.tar` in the repository's [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs).
