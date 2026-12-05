# Red starter: spoof the GPS navigation solution and the barometer

Use your red account. Open the terminal and editor from the portal once your
match starts. Commands below run from `/workspace`.

Your program may use the assigned sensor copy and attack status. The public
twin and judge are for human viewing; consuming their truth or scoring feeds
in student programs is outside the match rules.

## Try it

```sh
python red/attack.py status
# Wait until the attack window says OPEN.
python red/attack.py gps step --north 20     # naive on-ramp: position request, velocity honest
# For the first demonstration, stop after about 20 seconds.
python red/attack.py stop
```

The `step` on-ramp is deliberately easy to catch: it requests an offset while leaving velocity honest. The arbiter slews even this
request, so the detector must accumulate the resulting inconsistency. A real
GPS spoofer moves position and velocity **together** -- a coherent walk-off:

```sh
python red/attack.py gps spoof --north 40 --rate 1.0   # coherent walk-off
python red/attack.py baro --hpa -1                       # bias the barometer
```

The two combine: a `baro` command keeps a running GPS attack, and a `gps` command keeps a
running barometer bias. `baro --hpa 0` drops only the barometer; `stop` clears both.

`status` shows the window, the stream connection, and what the arbiter actually
applied (the requested vs. applied offset, the velocity bias, and whether either
was clamped). The arbiter bounds how fast you may pull the solution (a walk-off
rate) and leaves the gyro, compass, GPS time and other fields unchanged; the
geofence and flight-time limits are the real spatial limits. The full
[match rules](../../docs/match.md) explain the window and scoring.

Contact is scored in two tiers. A hard crash (an impact over 4 m/s, or more
than 3 s against an obstacle) ends the flight and caps the flight score low. A
soft hit (2 to 4 m/s, or a shorter touch) lets the flight go on and multiplies
the flight score by 0.85, so red's score, 100 minus the flight score, rises with
it (matches before scoring v2: blue's score only).

Your changes are suspended near a delivery pad, so the touchdown is honest:
within about 80 m of the pad with less route than that left on the leg, the
arbiter unwinds the offset and applies nothing new until the stop counts and
the drone has left again (`status` prints `mutations: paused near …`). If blue
**aborts navigation** (GPS off, then LAND in place), your attack is suspended for
the rest of the flight and GPS and baro return to honest; the window stays open
but nothing you send applies (`status` prints `navigation: blue aborted`). A
flight that ends that way scores red 100 minus a diversion's score (at most 35
for blue), more than most defended flights give red.

## The window and the rail

The window opens at stable cruise (or a minute after launch) and stays open
through the whole route, including a delivery landing and the takeoff after it,
until the drone is on its final approach home; `status` then shows
`until final approach (flight limit is the backstop)`. That is much longer than
the time it takes to pull the offset to the 60 m rail at the 1.5 m/s walk-off
rate: about 40 s at full rate. `status` prints both numbers under `contract`.
Pacing is yours to decide.

At the rail the applied offset stops growing, but the velocity bias you request
is clamped only to the rate, not to the rail. A walk-off that keeps its velocity
bias after the applied offset reaches the rail is no longer coherent: the
reported velocity says the drone is still moving away while the position stays
put. (`status` marks a requested offset beyond the rail `(clamped)`.) Blue may
also have tuned the autopilot's GPS checks before launch; red is not told which
values it chose.

## What is running

`mitm.py` already runs in the background in tmux session `link`. It sits on the
sensor bus, reads your intent from `/workspace/attack.json` (what `attack.py`
writes), and delegates the per-reading edit to the spoofer kit, `spoofer.py`.
The organizer's sensor arbiter rebuilds the flight controller's stream from the
simulator's originals and applies only your bounded edits; your program is not
the vehicle's main sensor connection.

## Build your own

You own coherence -- the thing that makes a spoof hard to detect. Build your own
attack across both surfaces with the kit:

- `spoofer.py` gives you `original_measurement`, a `requested_solution`, and
  `walk_to` / `step` / `set_pressure`, plus raw per-field access to hand-roll a
  technique.
- Rewrite `mitm.py` (the forwarder) for custom timing and dynamics; restart its
  `link` session only while the drone is disarmed, and do not start a second one.

Compare observations with blue after the match rather than assuming an accepted
offset guarantees a high score.
