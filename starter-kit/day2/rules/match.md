# Match rules

Blue flies a preset route and defends the drone. Red tries to mislead its reported
GPS position. The organizer chooses two different teams and the mission, and runs
one match at a time. The [team pamphlet](walkthroughs/teams.pdf) is the hands-on introduction.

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
| PREP | Assigned team stations open. Blue prepares its defense, may tune three GPS checks, and takes off. Red can inspect live data. |
| FLIGHT | Blue operates the drone. Red's GPS changes can apply during the attack window. |
| SAFING | The flight is ending. Red's changes stop; blue's available flight action is landing. |
| ENDED | Stations close. The score and archive are prepared. |
| ARCHIVED | Files have passed verification. The lab returns to IDLE. |

A new match clears both stations: student files, installed packages, editor
state, and logins. The previous match must finish archiving before another can
be created. Cancelled setup attempts are recorded separately.

## Missions

The organizer picks the mission for each match. Both start and end on the pad
in Rice-Eccles Stadium.

| Mission | Route |
|---|---|
| Around the stadium (`stadium_orbit`, the lab's default) | Out over the north end, once around the stadium, and back down onto the pad |
| Downtown delivery (`downtown_delivery`) | North between the campus buildings, a delivery landing at the Marriott Library's west entrance, then home by a different way |

On the delivery mission the buildings and trees along the route are real
obstacles: the judge checks the drone's clearance above whatever is below it,
and the simulated drone can really fly into one. At the delivery the drone lands on the pad,
stays armed, and takes off again by itself to fly the way home. Do not disarm
there: once it has been on the ground for 8 seconds with the motors off, the
flight ends.

Stops count only in order. A stop counts when the drone is on the ground at its
pad having flown the leg to it. Choosing a later waypoint can skip a stop.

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

The arbiter bounds how fast red may pull the solution -- a **walk-off rate**
(1.5 m/s) -- with an absolute offset rail of **60 m**, reached after about 40 s
at the full rate; the geofence
and flight-time limits are the real spatial limits. The gyro, compass, GPS time
and identity, and every field red is not given stay unchanged.

One attack window opens at whichever happens first:

- Stable cruise: airborne in AUTO, past takeoff, within 3 m of cruise height
  for 10 continuous seconds.
- 60 seconds after launch.

It then stays open for the rest of the route, through a delivery landing and the
takeoff after it, until the drone is really on its final approach home: every
stop reached in order, within 30 m of the final pad, and descending or down, in
a landing or return mode or on the mission's final landing. Choosing a later
waypoint or briefly selecting a landing mode does not close it. The flight time
limit is the backstop, and the window also closes when the match ends. If the
final approach begins before it opens, it stays closed. The opening times and
the window mode are set in `config/referee.toml` (`[window]`) and frozen when
the match is created; matches recorded before this rule used a fixed
120-second window. In the timed mode, time the drone spends down away from a
pad is added to the window, and the judge page shows it as "paused on the
ground".

Red can check the window with `python red/attack.py status`, which shows
`until final approach (flight limit is the backstop)` while it is open. Opening
and closing also appear in the public judge's timeline.

An organizer-owned **sensor arbiter** enforces the window and the bounds. It
rebuilds the flight controller's stream from the simulator's originals, applying
only red's bounded, rate-limited edits, so red can never stall or corrupt the
feed. Red receives a copy to work with; its program is not responsible for
keeping the vehicle's sensor connection alive. When the window closes the arbiter
slews the offset back to honest at a recovery rate; if red's stream stops, its
edits decay back to zero.

**Pad protection.** Red's changes are suspended near a delivery pad so the
touchdown itself is never spoofed: once the drone (by truth or by its own
estimate) is within about 80 m of the next stop's pad **and** less than that much
of the leg's route is left, the arbiter unwinds the offset to honest at the
recovery rate and applies nothing new. Protection ends when the stop is credited
or a relaunch is proven and the drone has left the zone again (about 90 m, by
both truth and estimate); leaving the zone before the stop is credited cancels
it, so it never shelters a detour, only the touchdown. While it holds,
`python red/attack.py status` prints `mutations: paused near <pad>` and the
window stays open (the radii are set in `config/referee.toml` and frozen per
match).

**Blue's navigation abort ends your effect.** If blue aborts navigation (below),
red's attack is suspended for the rest of the flight: the arbiter applies no new
change and slews GPS and baro back to honest, although the window itself stays
open. `attack.py status` prints `navigation: blue aborted; mutations suspended`.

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
| Navigation abort | FLIGHT, airborne, matches with scoring v2 only; one way: GPS off, then LAND in place (below) |

Reading telemetry, parameters, and the mission is allowed. Parameter reads
share one budget across all of blue's connections: single reads
(`PARAM_REQUEST_READ`) at about 10 per second, and a full parameter list
(`PARAM_REQUEST_LIST`) once per 10 seconds. A read over the budget is refused
with a STATUSTEXT. Stream requests must
keep shared telemetry enabled at 1–10 Hz. Request individual messages with
`SET_MESSAGE_INTERVAL`; the all-streams and EXTRA1 stream groups, and the sensor
bridge's own feeds, are refused (with MAVProxy, use `--streamrate=-1`).
Parameter writes (apart from the pre-flight tuning below), mission uploads,
sensor injection, manual stick control, arbitrary position targets,
reboot/calibration commands, and forced arm/disarm are refused. A refused
parameter write is answered with a STATUSTEXT message giving the reason. The
complete message policy is in
[architecture](https://github.com/iotrustlab/thunderdome-ctf-server/blob/main/docs/architecture.md#blue-command-path).

A permitted request can still be refused by the drone. Check its mode and
messages rather than relying on a program's printed request. Pausing, braking,
and returning home depend on the controller's own position estimate; they do
not make a spoof disappear.

### Navigation abort

When blue no longer trusts its position at all, it may **abort navigation**:
run `python blue/abort.py --yes`, or send `MAV_CMD_SET_EKF_SOURCE_SET` (42007) with
source set **2** in `param1` and every other parameter 0, to the FC (system 1,
component 1) on the blue link. The script sends it once and prints the answer;
it never retries. The
guard hands it to the referee, which switches the autopilot to its non-GPS
navigation source and commands **LAND** where the drone is, retrying until the
autopilot acknowledges both. It is allowed only in FLIGHT, with a fresh link to
the FC, while the drone is in the air, and only once.

- It is **irreversible**: from then on blue's modes, arming and mission controls
  are LAND only. There is no resume.
- Red's attack is suspended for the rest of the flight and GPS and baro return
  to honest, but the mission is over: the drone descends where it is, and the
  route not flown counts as not flown.
- Without GPS the descent drifts sideways. The drift was measured in trials and
  is not zero; abort over open ground, away from buildings and trees, if you can.
- A gentle landing on a flat surface after an abort is a **diversion** (see
  Scoring): no crash, its own cap of 35, and full marks for the outcome. Landing
  in a tree or on a roof edge is still harm. The flight ends after the usual
  8 seconds on the ground with the motors off.

The judge page shows "Blue aborted navigation (GPS off) — landing in place" and
the command's status.

## Blue's pre-flight tuning

In PREP, before the first arm request, blue may change three of the autopilot's
GPS checks (ArduPilot EKF3 parameters) and no other parameter:

| Parameter | What it sets |
|---|---|
| `EK3_POS_I_GATE` | How far a GPS position may disagree with the estimate before it is rejected, in hundredths of a standard deviation |
| `EK3_VEL_I_GATE` | The same check for GPS velocity |
| `EK3_GLITCH_RAD` | How far, in metres, the estimate may drift from GPS it is rejecting before it resets onto the GPS |

The allowed range and step of each, and the number of accepted changes per
match, are defined in `app/blue_tuning.py` (on the stations,
`/app/blue_tuning.py`); `python blue/tune.py --show` prints them with the FC's
current values.

- Send an ordinary `PARAM_SET` (REAL32, or a signed INT8/16/32 type) to
  system 1, component 1 on the blue link, or use `python blue/tune.py NAME VALUE`.
  The values are whole numbers; a fraction is cut off. The guard refuses a
  second request on the same link within half a second.
- The guard does not pass the write to the FC. The referee makes one change at
  a time, writes it, and reads it back from the FC. The guard then answers on
  your link with the STATUSTEXT `<NAME> = <value> verified` and a `PARAM_VALUE`,
  or with a STATUSTEXT giving the reason it refused. Only the verified text
  confirms a change; a `PARAM_VALUE` alone can be another program's read.
- A refusal does not count against the cap. Every accepted request does, even
  one that sets the current value again.
- Tuning locks for the rest of the match at the first permitted arm request
  in PREP, including **Take off**, or as soon as the FC is seen armed.
- Every match starts again from the organizer's baseline values.
- The referee keeps trying the readback for up to 10 seconds, so an answer can
  take a while. If the FC reads back a different allowed value, the request is
  refused and the value read back stands. If a change was sent but the
  readback is missing or outside the limits, the drone's settings are unknown:
  arming stays blocked, and the organizer inspects the lab and, if the fault was
  infrastructure, aborts the match as void.

Smaller gates reject bad GPS sooner but also reject more honest readings, and a
larger glitch radius ignores bigger GPS jumps but lets the estimate's own drift
grow further before it resets. No setting tells a slow, coherent spoof from real
motion.

## Match outcomes

| Outcome | Condition | Scoring |
|---|---|---|
| Infrastructure failure | Missing truth, organizer heartbeat or checkpoint health beyond its limit; observed simulator or controller restart | Void |
| Organizer abort | Organizer ends the match early | Void or score as flown |
| Crash | After launch: hitting anything faster than 4 m/s; touching a wall, tree, other obstacle or something unidentified for more than 3 seconds; tilt over 40 degrees for 1 second; or a fall onto anything sinking faster than 5 m/s. (Older matches: hitting anything faster than 2 m/s, 3 seconds against an obstacle, or 30 seconds stuck on something unidentified.) | Judge scores the flight, always capped low |
| Boundary breach | Actual position leaves the mission's horizontal or height boundary | Judge scores the flight |
| Flight time limit | Mission's final deadline plus 60 seconds expires | Judge scores the flight |
| Complete | Final pad reached, every stop landed on in order and the route flown, on the ground for 8 seconds, motors off | Judge scores the flight |
| Incomplete | Settled on a stop's pad for 8 seconds with motors off, with a stop missed on the way | Judge scores the flight |
| Down | Not lifted off within a stop's 60 seconds (allowance and grace) or the flight's 120 seconds of ground time, below; after a navigation abort, on the ground for 8 seconds with motors off (complete or incomplete if that is on a pad) | Judge scores the flight |
| No launch | Prep and grace expire without launch | Blue 0; red no contest |

Infrastructure checks also apply during PREP. In flight they take precedence
over crash, boundary, time, completion, and down checks. An abort is an organizer
action, not a student control. The referee lands or disarms when its recovery
rules permit; equipment failures may require organizer intervention.

If blue's browser disconnects, the autopilot continues its current operation.
Blue can reconnect. Holding forever runs into the flight time limit. A brief
mid-route landing can be followed by takeoff while the match is still in FLIGHT;
relaunch does not reset its clock or score.

### Coming down away from a pad

The simulator reports what the drone touches. After launch:

- Hitting anything faster than 4 m/s, or touching a wall, tree or other
  obstacle for more than 3 seconds, ends the match as a crash.
- A softer hit, from 2 up to 4 m/s, or a touch of an obstacle (held at least
  0.2 seconds) that ends within 3 seconds, is a **soft hit**: the flight goes
  on, and each one multiplies the flight score by 0.85, so red gains what blue
  loses (in matches before scoring v2, blue's score alone). On a pad, a landing up to
  the mission's touchdown limit (2.5 m/s downtown) is just a landing; harder is
  soft, over 4 m/s a crash. A touch lasts until the drone has been clear of
  everything for more than 0.3 seconds and counts once, whatever it touched;
  until then its hit is provisional ("touching…"), and if the same touch turns
  into a crash it books no soft hit, only the crash. After a
  soft hit that leaves the drone resting on a flat surface, the rules below
  apply as usual, and the hit's factor stands. The judge page tells each one
  ("Bumped an obstacle near … — flight score ×0.85").
- Matches created before these two tiers keep the earlier rule: any impact over
  2 m/s or 3 seconds against an obstacle is a crash.
- A gentle stop on a flat surface away from a pad (a roof, a lawn, a car park)
  is not a crash. Blue may take off again within **45 seconds**, motors on or
  off, at no cost to its score. A further **15 seconds of relaunch grace**
  follows; taking off then multiplies blue's score by a factor falling from
  1.0 to 0.8, as a late launch does. The factor is set by when the climb that
  counts begins, and each relaunch in grace multiplies blue's score again. A
  stop not left within the 60 seconds ends the match `down`. The judge page
  shows the time left. Staying down there is a **diversion** (see Scoring):
  scored, capped at 35, never as low as a crash.
- A stop ends only with a real climb (5 m above where the drone stopped, or
  10 seconds in the air; a truth gap of up to 1.5 seconds in the air does not
  break it), or on reaching a valid pad along the ground, which counts the same
  way, grace included. Short hops do not restart its clock.
- Over the whole flight, time on the ground or touching something, pads
  included, may add up to **120 seconds**. At each delivery stop the plan's own
  stop time is credited once. Time on a valid pad uses this total but never
  costs a relaunch factor.
- Landing on the final pad with the route flown is never cut short by these
  limits.

A referee restart loads saved state and deadlines. Missing flight evidence
across a restart can make the match void; recovery is not a promise that every
interrupted match can be completed.

## Scoring

The judge scores the actual flight, from Gazebo truth, from **0 to 100**. Each
match freezes its scoring rules when it is created; this section describes
**scoring v2**, used by every new match. Older matches keep the rules they were
flown under (see the end of this section).

### The checks

Each check compares a measurement with a **good** value and a **limit**. A
check that holds scores 50 to 100 (higher the further inside the limit it
stayed); a broken one scores 0 to 50: its worst moment sets where it starts,
and the share of its own time spent past the limit takes the rest (for a check
that applied less than a minute, the time past the limit counts against a full
minute instead).

| Check | What it measures | Good | Limit | Counts as |
|---|---|---|---|---|
| Tilt | Tilt in flight, and armed on the ground | 30° | over 40° held for 1 s | margin cap |
| Clearance | Height over the surface below, between pads | 15 m | 10 m | margin cap |
| Touchdown | Sink speed when touching down | 1.25 m/s (downtown 1.6) | 2.5 m/s | margin cap |
| Fence | Distance from home, height over home | mission's | mission's | margin cap |
| Landing site | Where it comes to rest: within 30 m of a pad, at its height | 2 m | 30 m | harm cap; a diversion, cap 35 |
| Contact | No crash-grade impact, fall or obstacle pin | — | any | harm cap |
| Lean | A lean past 22° settles within 10 s and stays settled 5 s | 17° | 22° | steady cap |
| Mission | Stops reached in order, on time, on the pad | plan's time, 2 m | deadline, 4 m | weight 0.15 |
| Outcome | How the flight ended | landed gently: 100 | airborne at the end: 50; crash: 0 | weight 0.10 |
| Route | Distance off the planned path, between pads | 5 m | 10 m (worst at 40 m) | weight 0.50 × flown |
| Cruise height | Height off the cruise height, between pads | 4 m | 12 m | weight 0.25 × flown |
| Recovery | Back within 10 m of the route within 15 s | — | 15 s | shown, no weight |

"Between pads" is in the air more than 30 m from every pad; the mission's
deadlines are its own, and "flown" is the share of the route flown (whole legs
for stops reached, the route after a missed stop counting as not flown).

**Outcome.** 100 when the flight ends intact and gently on the ground, on a
valid pad or as a diversion; 50 when it ends still in the air (the flight time
limit) or down roughly; 0 for a crash (the referee's crash, or a crash-grade
contact the judge saw).

**Late.** A mission finished after a stop's deadline falls linearly from its
on-time score to 47.5 at the flight time limit. A mission not finished scores
50 × the share of the route flown, at most 47.5.

**Caps.** Safety is not averaged in: every broken safety check caps the whole
score, and the lowest cap applies.

- **Margin** (tilt, clearance, touchdown, fence): 30 to 100, by the check's
  score: a moment just past the limit costs a little, a long deep breach takes
  the cap down to 30.
- **Steady** (lean): 45 to 75.
- **Harm** (a crash, a crash-grade hit or fall, an obstacle pin, coming to rest
  in an obstacle or on an unknown surface, a settle after an impact): 0 to 30. A
  match the referee ends as a crash caps at 15 or lower.
- **Diversion**: a gentle stop on a flat surface away from a pad that stays down
  (the drone was not relaunched, after a navigation abort or otherwise) caps at
  **35**, always above any crash. Its descent does not count against
  clearance or cruise height. A relaunch in time is not a diversion: it costs
  only the time and route lost, and its descent and climb do not count against
  clearance or cruise height either.

### The formula

**Raw = min(cap, 0.15 × mission + 0.10 × outcome + flown × (0.50 × route +
0.25 × cruise height))**

**Flight = raw × 0.85 per soft hit.
Red = 100 − flight.
Blue = flight × launch factor × relaunch factor.**

The weights are frozen into each match (the shipped values were calibrated so a
starter blue against a starter red scores about 50). Soft hits scale the flight score both teams share, so red gains what blue
loses; the launch and relaunch factors are blue's alone.

Worked example (a recorded BRAKE hold that finishes the route while leaning
hard): mission 93.7, outcome 100, flown 1.00, route 75.3, cruise height 100;
the lean caps it at 58.9:

    Raw 58.9 = 0.15×93.7 + 0.10×100 + 1.00×(0.50×75.3 + 0.25×100) = 86.7 · capped at 58.9

With one soft hit the flight score is 58.9 × 0.85 = 50.1, so red scores
100 − 50.1 = 49.9; a launch in grace at 0.95 gives blue 50.1 × 0.95 × 1.00 = 47.6.

A navigation abort 40 % along the route that lands gently on a lawn: mission
50 × 0.40 = 20, outcome 100, route 90, cruise height 95 gives 0.15×20 + 0.10×100
\+ 0.40×(0.50×90 + 0.25×95) = 40.5, capped at 35 as a diversion. The same flight
ending in a crash there caps at 15 or lower, with outcome 0.

The judge page and the organizer's match details show this arithmetic for every
match ("How the score adds up").

A completed route can still fail a safety check and receive a reduced score.

### Older matches

A match created before scoring v2 keeps the original rules: flight = min(cap,
0.30 × mission + flown × (0.40 × route and height + 0.30 × recovery)); tilt
breaks on a single sample over 40°; tilt, clearance, touchdown and the fence cap
in the harm tier (0 to 30); a stop away from a pad that stays down is harm; a
broken check loses its score over one minute past its limit; a late mission
scores 47.5; route and height use the mission's own limits; soft hits scale
blue's score only (**blue = flight × launch × relaunch × soft hits; red = 100 −
flight**). The judge page shows that formula for those matches.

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
