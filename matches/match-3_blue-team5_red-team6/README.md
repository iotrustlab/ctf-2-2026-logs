# Match 3: Blue Team 5, Red Team 6

Monday 30 November 2026, launched 16:00 (Mountain Time). Simulator lab.

![Flight](flight.png)

*Blue line: where the drone actually flew (simulator ground truth). Red dotted line: where the autopilot believed it was. Right: the GPS offset red applied, the resulting error in the autopilot's estimate, the true altitude and the barometer bias.*

## What happened

No sensor change from red reached the drone. The arbiter recorded zero applied offset for the whole attack
window (33 s to 153 s). Team 6's shell history shows several attempts at the attack command.

Team 5 flew the orbit without interruption and landed 1.3 m from the pad at 311 s.

## Match record

| | |
|---|---|
| Mission | Stadium orbit (take-off and landing at Rice-Eccles Stadium) |
| Attack allowed | GPS walk-off + baro: GPS offset up to 250 m, walk rate 1.5 m/s, barometer 1 hPa |
| Attack window | 33 s to 153 s after launch |
| Blue EKF tuning | not available on day 1 |
| Flight time | 319 s (5:19) |
| How it ended | down 1.3 m from the final pad, route flown, FC disarmed |
| Stop: Rice-Eccles Stadium | 311 s, 1.3 m from the pad (allowed 471 s) |
| Referee score | **Blue 99.6 · Red 0.4** |

## Code and files

**Blue: Team 5** ([`blue-team5/`](blue-team5/))

- The starter kit, unchanged.

**Red: Team 6** ([`red-team6/`](red-team6/))

- The starter kit, unchanged.
- Shell history: [`.zsh_history`](red-team6/.zsh_history)

## Logs in this folder

- [`timeline.txt`](timeline.txt): every mode change, blue command, red change, referee event and a truth sample every 10 s, in seconds after launch.
- [`referee/`](referee/): the referee's archive for this match. See [reading the logs](../../docs/reading-the-logs.md).
- Autopilot dataflash log, sensor wires and simulator process logs: `match-3-raw.tar` in the repository's [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs).
