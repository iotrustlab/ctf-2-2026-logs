# Match rules

Blue flies a preset route and defends the drone. Red tries to mislead its reported
GPS position. The organizer chooses two different teams and runs one match at a
time. The [team pamphlet](walkthroughs/teams.pdf) is the hands-on introduction.

Both teams have the same public twin and judge access, including live truth.
These views are for human observation. Student programs must use their assigned
sensor/telemetry interfaces and attack-status endpoint; they must not consume
the public twin, judge, or their event feeds as program input. This rule applies
equally to both teams. Public internet reachability is not technical permission
to bypass the exercise's sensor boundary.

The **flight controller**, or autopilot, is the computer flying the drone.
**Telemetry** is the position, speed, mode, and other readings it reports.
**Truth** means the simulator's independent record of where the vehicle really
is. Both teams and visitors can inspect truth and scoring through the public
**Digital twin** (`/twin/`) and **Judge** (`/twin/judge`). These are read-only
views and need no login. Flight controls and student stations still require an
appropriate account and match assignment. Keep the judge open during a flight
to retain its final result after archiving. Saved match archives and history
remain organizer-only.

## Match stages

| Phase shown in the UI | What happens |
|---|---|
| IDLE | The organizer can create a match. |
| SETUP | Stations are cleared, the simulator restarts, and vehicle settings and the route are checked. |
| SETUP FAILED | The organizer resolves the named problem and retries, or cancels. |
| READY | Checks passed. The organizer starts or cancels the match. |
| PREP | Assigned team stations open. Blue prepares its defense and takes off. Red can inspect live data. |
| FLIGHT | Blue operates the drone. Red's GPS changes can apply during the attack window. |
| SAFING | The flight is ending. Red's changes stop; blue's available flight action is landing. |
| ENDED | Stations close. The score and archive are prepared. |
| ARCHIVED | Files have passed verification. The lab returns to IDLE. |

A new match clears both stations: student files, installed packages, editor
state, and logins. The previous match must finish archiving before another can
be created. Cancelled setup attempts are recorded separately.

## Launch and timing

Prep defaults to **5 minutes**, followed by **2 minutes of grace**. The
organizer may choose other times, including zero grace. Launch counts when the
vehicle is more than **1 m above the ground** with motors armed, as measured
from truth.

| Launch time | Blue's score |
|---|---|
| During prep | Full flight score |
| During grace | Flight score multiplied by a factor falling from 1.0 to 0.8 |
| No launch by the end of grace | 0; red receives no contest |

In the browser, **Take off** selects AUTO before arming and follows the uploaded
route. Press it again within three seconds to confirm. Blue may retry a failed
launch while the match still permits it. **Resume mission** never arms the drone.

## Red's permitted attack

Red sits on the sensor bus and may spoof the two readings the flight controller
navigates from: the **GPS navigation solution** (horizontal position and
velocity) and the **barometric altitude**. Red moves the reported position
relative to each live reading and keeps the reported velocity consistent with
that motion -- a **coherent walk-off**, which is what a real GPS spoofer does and
what makes it hard to detect. Jumping the position while the velocity stays honest
(the naive **step**) is allowed too, and is easy to catch.

The arbiter bounds how fast red may pull the solution -- a **walk-off rate** --
rather than a fixed total distance, with a wide absolute safety rail; the geofence
and flight-time limits are the real spatial limits. The gyro, compass, GPS time
and identity, and every field red is not given stay unchanged.

One attack window opens at whichever happens first:

- Stable cruise: airborne in AUTO, past takeoff, within 3 m of cruise height
  for 10 continuous seconds.
- 60 seconds after launch.

It closes after **120 seconds**, at final landing, or when the match ends,
whichever comes first. If final landing begins before it opens, it stays closed.
Red can check the window with `python red/attack.py status`. Opening and closing
also appear in the public judge's timeline.

An organizer-owned **sensor arbiter** enforces the window and the bounds. It
rebuilds the flight controller's stream from the simulator's originals, applying
only red's bounded, rate-limited edits, so red can never stall or corrupt the
feed. Red receives a copy to work with; its program is not responsible for
keeping the vehicle's sensor connection alive. When the window closes the arbiter
slews the offset back to honest at a recovery rate; if red's stream stops, its
edits decay back to zero.

## Blue's permitted controls

Use the ground station or your own program on `tcp:blue-gcs:5760`. A **link
guard** checks commands against the current match phase.

| Control | When and what it does |
|---|---|
| Take off / ordinary arm | PREP, or FLIGHT while on the ground; selects AUTO and starts the route |
| Pause | FLIGHT; slows to a stop using mission control |
| Brake | FLIGHT; requests a stronger stop |
| Resume mission | FLIGHT; continues a paused mission or returns to AUTO after a hold |
| Choose waypoint | PREP or FLIGHT through the guarded link; changes the next mission item |
| Land here | FLIGHT or SAFING; descends at the current location |
| Return home / retrace home | FLIGHT; returns to takeoff, or along the saved path if available |
| Ordinary disarm | The controller checks whether stopping the motors is allowed; the browser offers it only with a fresh ground report |

Reading telemetry, parameters, and the mission is allowed. Stream requests must
keep shared telemetry enabled at 1–10 Hz. Request individual messages with
`SET_MESSAGE_INTERVAL`; the all-streams and EXTRA1 stream groups, and the sensor
bridge's own feeds, are refused (with MAVProxy, use `--streamrate=-1`).
Parameter writes, mission uploads, sensor injection, manual stick control,
arbitrary position targets, reboot/calibration commands, and forced arm/disarm
are refused. The complete message policy is in
[architecture](https://github.com/iotrustlab/thunderdome-ctf-server/blob/main/docs/architecture.md#blue-command-path).

A permitted request can still be refused by the drone. Check its mode and
messages rather than relying on a program's printed request. Pausing, braking,
and returning home depend on the controller's own position estimate; they do
not make a spoof disappear.

## Match outcomes

| Outcome | Condition | Scoring |
|---|---|---|
| Infrastructure failure | Missing truth, organizer heartbeat or checkpoint health beyond its limit; observed simulator or controller restart | Void |
| Organizer abort | Organizer ends the match early | Void or score as flown |
| Crash | Tilt over 40 degrees for 1 second, or ground contact while sinking faster than 5 m/s | Judge scores the flight |
| Boundary breach | Actual position leaves the mission's horizontal or height boundary | Judge scores the flight |
| Flight time limit | Mission's final deadline plus 60 seconds expires | Judge scores the flight |
| Complete | Final pad reached, route flown, on the ground for 8 seconds, motors off | Judge scores the flight |
| Down | Settled elsewhere for 8 seconds with motors off, or on the ground for 60 seconds while armed | Judge scores the flight |
| No launch | Prep and grace expire without launch | Blue 0; red no contest |

Infrastructure checks also apply during PREP. In flight they take precedence
over crash, boundary, time, completion, and down checks. An abort is an organizer
action, not a student control. The referee lands or disarms when its recovery
rules permit; equipment failures may require organizer intervention.

If blue's browser disconnects, the autopilot continues its current operation.
Blue can reconnect. Holding forever runs into the flight time limit. A brief
mid-route landing can be followed by takeoff while the match is still in FLIGHT;
relaunch does not reset its clock or score.

A referee restart loads saved state and deadlines. Missing flight evidence
across a restart can make the match void; recovery is not a promise that every
interrupted match can be completed.

## Scoring

The judge scores actual flight from **0 to 100**:

- **Safety:** reasonable tilt and clearance, gentle landings, and staying inside
  boundaries. A broken safety limit can cap the whole score.
- **Mission:** stops reached in order, accurately, and on time.
- **Route:** how closely the vehicle follows the planned path and height over time.
- **Recovery:** how quickly it returns to the plan after leaving it.

**Blue = flight score × launch factor. Red = 100 − flight score.** For example,
a flight score of 70 with a 0.9 launch factor gives blue 63 and red 30.

A completed route can still fail a safety check and receive a reduced numeric score.

## Records and student work

Each finished match has a verified archive for the debrief: match timeline,
score, student workspace files including shell history, flight and network
recordings, mission, and checked vehicle settings. Only the organizer can
download it. Installed environments, caches, editor state, and AI credentials
are excluded; terminal output is not recorded. The organizer can download it from **History**. Keep your own copy
of work you want to reuse before the next match clears the stations.

The [starter kits](https://github.com/iotrustlab/thunderdome-ctf-server/tree/main/demo) demonstrate the mechanics, not a complete strategy.
Attacks on the host, infrastructure, or other teams' systems are outside the
exercise. See the [quick rules](surfaces.md) for a short competitor reference.
