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

`status` shows the window, the stream connection, and what the arbiter actually
applied (the requested vs. applied offset, the velocity bias, and whether either
was clamped). The arbiter bounds how fast you may pull the solution (a walk-off
rate) and leaves the gyro, compass, GPS time and other fields unchanged; the
geofence and flight-time limits are the real spatial limits. The full
[match rules](../../docs/match.md) explain the window and scoring.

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
