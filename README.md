# Thunderdome CTF-2 (2026): match logs and team code

This is the archive of the second Thunderdome capture-the-flag, run by [IoTrust Lab](https://iotrustlab.com/) on
30 November and 2 December 2026. It holds every official match: the code each team ran, their shell history, the
referee's records and the flight logs. It is meant as a record of the event and as material for the teams to go
back through.

## The CTF in brief

Thunderdome is a drone security testbed built at IoTrust Lab. ArduPilot, the open-source autopilot used on real
drones, flies a simulated quadcopter over a model of the University of Utah campus. Each team works from a browser
workstation on the lab server.

In every match one team flies and the other attacks.

- **Blue** flies an autonomous mission. Blue watches the telemetry, can run its own detection scripts, switch
  between the allowed flight modes (BRAKE, RTL, SMART_RTL, LAND, AUTO) and, on day 2, tune three EKF checks before
  arming. Blue's commands pass through a link guard that enforces these rules.
- **Red** changes the drone's sensor readings: GPS horizontal position and velocity, and barometric pressure. The
  changes go through a sensor arbiter that limits their size, rate and timing. Red can only act while the attack
  window is open.
- **The referee** scores the flight from 0 to 100 using the simulator's ground truth, not what the drone believes.
  Red's score is 100 minus blue's flight score.

| | Day 1, 30 November | Day 2, 2 December |
|---|---|---|
| Mission | Orbit of Rice-Eccles Stadium, one landing | Delivery: Rice-Eccles Stadium to the Marriott Library pad and back |
| Attack window | 120 s from stable cruise | From stable cruise to the end of the flight, paused near the pads |
| GPS offset limit | 250 m | 60 m |
| Blue EKF tuning | not available | three checks, before arming |

Each team flew once and attacked once on each day. Match 7, the final, was flown on the hardware rig: a real flight
controller with motors, mounted in a gimbal and coupled to the simulated campus.

## Matches

| # | Date | Mission | Blue | Red | Referee score (blue / red) |
|---|---|---|---|---|---|
| [1](matches/match-1_blue-team3_red-team4/) | 30 Nov | Stadium orbit | Team 3 | Team 4 | 34.2 / 65.8 |
| [2](matches/match-2_blue-team1_red-team2/) | 30 Nov | Stadium orbit | Team 1 | Team 2 | 58.9 / 41.1 |
| [3](matches/match-3_blue-team5_red-team6/) | 30 Nov | Stadium orbit | Team 5 | Team 6 | 99.6 / 0.4 |
| [4](matches/match-4_blue-team6_red-team5/) | 2 Dec | Delivery | Team 6 | Team 5 | 61.94 / 34.1 |
| [5](matches/match-5_blue-team2_red-team1/) | 2 Dec | Delivery | Team 2 | Team 1 | 61.1 / 38.9 |
| [6](matches/match-6_blue-team4_red-team3/) | 2 Dec | Delivery | Team 4 | Team 3 | 36.0 / 64.0 |
| [7](matches/match-7_blue-team2_red-team3_hardware-final/) | 2 Dec | Delivery, hardware rig | Team 2 | Team 3 | 14.0 / 86.0 (not counted) |

Scores are the referee's, as recorded at the event.

Teams: see [teams/](teams/) for each team's two matches and the code they wrote.

## What is in a match folder

```
matches/match-6_blue-team4_red-team3/
├── README.md            what happened, the match record, links to the code
├── flight.png           true path, the autopilot's estimate, red's offsets over time
├── timeline.txt         readable event log, seconds after launch
├── blue-team4/          blue's workspace when the match ended
│   ├── blue/            starter kit plus anything the team added or changed
│   ├── changes-from-starter/   diffs, where the team edited a starter file
│   ├── START-HERE.txt   the note the workstation showed
│   └── .zsh_history     the team's shell history
├── red-team3/           red's workspace, same layout
└── referee/             the referee's archive (scores, journal, wires, ground truth)
```

[docs/reading-the-logs.md](docs/reading-the-logs.md) explains every file in `referee/` and how to load it.

[starter-kit/](starter-kit/) has the kit and the rules documents as the teams received them on each day. Diff your
own workspace against it to see exactly what you changed.

## Raw logs

The larger logs are attached to the [raw-logs release](https://github.com/iotrustlab/ctf-2-2026-logs/releases/tag/raw-logs),
one tar file per match (75–155 MB each):

- the autopilot's dataflash log (`processes/logs/00000001.BIN.gz`), readable with MAVExplorer or `mavlogdump.py`
- the full sensor streams at the arbiter (`wire/sensor-in`, `sensor-out`, `sensor-red`)
- the simulator, bridge and viewer process logs, and the autopilot's parameter storage

`SHA256SUMS` in the release covers the tar files.

## Not included

- **The referee's replay bundle.** Each archive also holds a copy of the referee and scoring source used to replay
  the match. That code belongs to the lab's private server repository and is left out, together with the file list
  of that repository.
- **Match 7.** The detailed logs and team code for the hardware-rig final are not available at this time. The
  match page has the result as recorded.
- **Practice matches.** Only official matches are here.

## Times and positions

- Times in the READMEs and `timeline.txt` are seconds after launch. `wall` fields in the logs are Unix time; the
  event ran on Mountain Time (UTC−7).
- Positions are metres north and east in the simulator's local frame. The route in `score.json` and the ground
  truth in `truth.jsonl.gz` use the same frame.

## Code

`tools/timeline.py` rebuilds `timeline.txt` from a match's `referee/` folder (needs `pymavlink`).

The team code in this repository is the work of the students in each team, shared for the class.
