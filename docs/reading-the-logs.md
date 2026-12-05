# Reading the logs

Every match folder has a `referee/` directory: the referee's own archive of the match. Logs ending in `.jsonl`
have one JSON object per line; `.gz` files are gzip-compressed. Every record carries `wall`, the Unix time it was
written. Subtract the launch time (`score.json` → `judge.timeline.launch_wall`) to get seconds after launch.

```python
import gzip, json

def read(path):
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rt') as f:
        return [json.loads(line) for line in f]

score = json.load(open('referee/score.json'))
launch = score['judge']['timeline']['launch_wall']
guard = read('referee/wire/guard.jsonl.gz')
for r in guard:
    if r['msg'] == 'COMMAND_LONG' and 'SET_MODE' in r['reason']:
        print(f"{r['wall'] - launch:7.1f}  {r['client']}  {r['reason']}")
```

## The referee's result

**`score.json`**: the final result. `scores` has the blue and red scores; `flight_score`, `launch_factor` and
`relaunch_factor` show how blue's score was put together. `judge` holds the detail:

- `stops`: each landing pad, its deadline, how long the leg took and how far from the pad the drone landed
- `events`: the referee's own commentary, the same lines shown on the match page during the event
- `track`: the true position, sampled evenly over the flight (`t` seconds long); the first three values of each
  sample are north (m), east (m) and altitude (m)
- `route`: the planned route as `[north, east]` points
- `formula` (day 2): the score breakdown. Service, outcome, route and altitude are weighted 0.15, 0.10, 0.50 and 0.25

**`match.json`**: the match as the referee ran it: teams, mission, the attack limits, blue's EKF tuning,
deadlines, setup checks, phases and the actions the referee took.

**`journal.jsonl`**: the referee's event journal: phase changes, the attack window opening, pausing and closing,
tuning requests, launch, relaunches and termination.

**`reviews/`** (Match 6 only): the organizers' amendment that reclassified the match from practice to official.

## What blue did

**`wire/guard.jsonl.gz`**: every MAVLink message blue sent towards the autopilot, with the guard's verdict:
`msg` (message type), `allowed`, and `reason` (for commands, the decoded command, e.g. `MAV_CMD_DO_SET_MODE: mode
BRAKE`). `client` is the sender's address on the lab network: the ground station and the blue terminal have
different addresses, so you can tell a click in the ground station from a script.

**`wire/blue-link.jsonl.gz`**: the raw bytes of blue's link, as hex, in both directions.

**`gcs-wire.jsonl.gz`**: the raw bytes of the ground station's link to the autopilot, as hex, with `direction`.
This is where the autopilot's own telemetry is: modes, arming, mission progress, status text and its estimated
position (`GLOBAL_POSITION_INT`). Decode it with pymavlink:

```python
from pymavlink.dialects.v20 import ardupilotmega as mav
parser = mav.MAVLink(None); parser.robust_parsing = True
for r in read('referee/gcs-wire.jsonl.gz'):
    if r['direction'] != 'fc_to_gcs':
        continue
    for m in parser.parse_buffer(bytes.fromhex(r['hex'])) or []:
        if m.get_type() == 'STATUSTEXT':
            print(f"{r['wall'] - launch:7.1f}  {m.text}")
```

## What red did

**`wire/arbiter.jsonl.gz`**: the sensor arbiter's log. Records with a `sensors` field are snapshots: for GPS, the
offset and velocity red `requested` and what was `applied` after the limits (`clamped` says whether a limit was
hit); for the barometer, the requested and applied pressure change in hPa. `window_open` says whether red was
allowed to act at that moment. The other records are the individual messages red sent, with `requested_m` and
`applied_m`.

## What actually happened

**`truth.jsonl.gz`**: ground truth from the simulator. Records without a `type` are physics samples: `t`,
`pos_ned` (north, east, down in metres), `vel_ned`, attitude, thrust, `armed`, `on_ground` and contact
information. Records with `"type": "link"` are status reports from the bridge between the simulator and the
autopilot.

## Setup records

- **`fc-baseline.json`**: the autopilot parameters the referee checked (and repaired if needed) before the match.
- **`mission-readback.json`**: the mission as uploaded and read back from the autopilot.
- **`debrief.json`**: which sources were archived and which, if any, were missing.
- **`manifest.json`**: a SHA-256 hash of every file in the original archive, including files that are only in the
  raw-logs release or were left out.

## In the raw-logs release

- `processes/logs/00000001.BIN.gz`: the autopilot's dataflash log. Unzip it and open it in MAVExplorer, or dump
  messages with `mavlogdump.py --types GPS,BARO,XKF1 00000001.BIN`.
- `wire/sensor-in`, `sensor-out`, `sensor-red`: the simulated sensor stream at the arbiter, as raw MAVLink hex.
  `sensor-in` is the clean stream, `sensor-out` is what the autopilot received after red's changes, and
  `sensor-red` is red's side. Larger streams are split into `.1` and `.2` parts.
- `bridge.jsonl.gz` and `processes/*.log.gz`: the simulator bridge, physics, SITL and viewer logs.
- `processes/eeprom.bin.gz`: the autopilot's parameter storage at the end of the match; `processes/terrain`: the
  terrain tile it used.
