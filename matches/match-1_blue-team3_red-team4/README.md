# Match 1: Blue Team 3, Red Team 4

Monday 30 November 2026, launched 15:32 (Mountain Time). Simulator lab.

![Flight](flight.png)

*Blue line: where the drone actually flew (simulator ground truth). Red dotted line: where the autopilot believed it was. Right: the GPS offset red applied, the resulting error in the autopilot's estimate, the true altitude and the barometer bias.*

## What happened

Team 4 requested a 180 m northward GPS walk at 1.5 m/s as the attack window opened (33 s). The applied offset
grew steadily and reached 180 m when the window closed at 153 s, then returned to zero.

Team 3 flew with a guard they wrote (`blue/guard.py`). It put the drone in BRAKE at 39 s, six seconds into the
window, and held it there while the offset grew. The mission resumed in AUTO at 222 s. The drone finished the orbit
and landed 0.9 m from the pad at 514 s; the deadline was 471 s.

## Match record

| | |
|---|---|
| Mission | Stadium orbit (take-off and landing at Rice-Eccles Stadium) |
| Attack allowed | GPS walk-off + baro: GPS offset up to 250 m, walk rate 1.5 m/s, barometer 1 hPa |
| Attack window | 33 s to 153 s after launch |
| Blue EKF tuning | not available on day 1 |
| Flight time | 522 s (8:42) |
| How it ended | down 0.9 m from the final pad, route flown, FC disarmed |
| Stop: Rice-Eccles Stadium | 514 s, 0.9 m from the pad (allowed 471 s) |
| Referee score | **Blue 34.2 · Red 65.8** |

## Code and files

**Blue: Team 3** ([`blue-team3/`](blue-team3/))

- Files the team created: [`blue/guard.py`](blue-team3/blue/guard.py), [`guard.jsonl`](blue-team3/guard.jsonl)
- Shell history: [`.zsh_history`](blue-team3/.zsh_history)

**Red: Team 4** ([`red-team4/`](red-team4/))

- The starter kit, unchanged.
- Shell history: [`.zsh_history`](red-team4/.zsh_history)

## Logs in this folder

- [`timeline.txt`](timeline.txt): every mode change, blue command, red change, referee event and a truth sample every 10 s, in seconds after launch.
- [`referee/`](referee/): the referee's archive for this match. See [reading the logs](../../docs/reading-the-logs.md).
- Autopilot dataflash log, sensor wires and simulator process logs: `match-1-raw.tar` in the repository's [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs).
