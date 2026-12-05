# Blue: defend the drone

Use your blue account. Open the ground station, terminal, and editor from the
portal once your match starts. Commands below run from `/workspace`.

Your job is to keep the drone flying its plan while red attacks its sensors. You
have two things: everything the flight controller reports, and the controls the
match lets you send. The **defense kit** (`blue/defense.py`) gives you both
programmatically so you can build your own detector and response.

Use the assigned FC telemetry for your program. The public twin and judge are
for human viewing; consuming their truth or scoring feeds in student programs
is outside the match rules.

## The kit

```python
import defense
m, hb = defense.link()            # connect over the guarded link, ask for every stream
obs, act = defense.Observer(m), defense.Actor(m)
while True:
    obs.poll()                    # obs.latest[...] and obs.cross_check() update
    ...                           # your detector, then your response via act
```

- **Observer** decodes every reading the autopilot sends -- what it *measures*
  (GPS, IMU, barometer) and what it *concludes* (position, attitude, its backup
  estimate, EKF variances). `obs.latest` holds the newest of each;
  `obs.cross_check()` hands you the independent comparisons a coherent spoof must
  eventually split apart (reported GPS vs the estimate, GPS altitude vs the backup
  attitude's altitude, EKF variances, vibration). What disagreement means, and how
  sure you must be, is your call.
- **Actor** sends only the controls the match grants blue: `brake()`, `land()`,
  `rtl()`, `smart_rtl()`, `resume_auto()`, `pause()`/`continue_()`,
  `set_mission_current()`, `mission_start()`. The kit omits launch and disarm helpers; use the ground station or raw
  MAVLink under the phase and ground-state rules. GUIDED is forbidden.
- **Defender** is a scaffold: subclass it, write `detect(observer)` and
  `respond()`, call `.run()`. Build whatever detector you like on top.

Real GPS-spoof detection compares independent sensors (does the GPS solution still
agree with the drone's own inertial dead-reckoning and its barometer?) and watches
the estimator's own confidence. The kit exposes all of it; the detector is yours.

## The demo defense

`watchdog.py` is one worked example built on the kit, and it is deliberately
simple. It accumulates GPS movement that the reported velocity does not explain,
using a slowly decaying residual. When that residual crosses its threshold it
requests BRAKE, then rejoins with AUTO when the residual clears.

```sh
python blue/watchdog.py            # observe only
python blue/watchdog.py --respond  # hold with BRAKE, rejoin with AUTO
```

To see it work, start the response version **before takeoff**, use **Take off** in
the ground station and confirm within three seconds, then have red run the on-ramp
attack after its window opens:

```sh
# on red's terminal
python red/attack.py gps step --north 20
# ~20 s later
python red/attack.py stop
```

The watchdog prints `ALARM`, asks the drone to `BRAKE`, and on `stop` prints
`CLEAR` and asks for `AUTO`. Check the ground station to see whether the requested
mode actually changed -- a request is not proof.

## Pre-flight tuning

In PREP, before the first arm request, you may change three of the autopilot's
GPS checks (ArduPilot EKF3) and no other parameter. `tune.py` reads and sets them:

```sh
python blue/tune.py --show                # the FC's values and the allowed range
python blue/tune.py EK3_GLITCH_RAD 30     # ask for one change
```

- `EK3_POS_I_GATE` and `EK3_VEL_I_GATE`: how far a GPS position or velocity may
  disagree with the estimate before it is rejected.
- `EK3_GLITCH_RAD`: how far (m) the estimate may drift from GPS it is rejecting
  before it resets onto the GPS.

The guard does not forward the write. The referee writes the value, reads it
back from the FC, and the guard answers on your link: `tune.py` reports success
only on the STATUSTEXT `<NAME> = <value> verified`, prints a refusal as given,
and never retries. A matching `PARAM_VALUE` is not proof; other programs' reads
reach your link too. Each accepted request counts toward the match's cap,
refusals do not; the guard refuses a second request within half a second.
Values are whole numbers (a fraction is cut off). Tuning locks at the first arm
request (Take off included) or when the FC is seen armed, and every match
starts from the baseline values. The referee retries the readback for up to
10 seconds; if it still cannot confirm a change that was sent, arming stays
blocked until the organizer decides. Parameter reads share a budget across all
of blue's connections, so `--show` asks once for each of the three values and
never fetches the whole list.
`--show` prints the limits from `/app/blue_tuning.py`, the file the guard and
referee enforce.

There is no free setting. Smaller gates reject bad GPS sooner but also reject
more honest readings, and while GPS is rejected the estimate drifts on the
inertial sensors alone. A larger glitch radius ignores a bigger GPS jump, but
lets that drift grow further before the reset. None of them tells a slow,
coherent spoof from real motion.

## Why it is only a start

The watchdog catches the on-ramp *step* because that attack moves position while
leaving velocity honest. A **coherent walk-off** (`red/attack.py gps spoof`) moves
position and velocity together, and a barometric attack moves height; this
one-sensor check walks straight past both. That is the point: the demo shows the
shape of a detector and a response, and the kit gives you everything you need to
build one that actually holds up. Investigate the cross-sensor comparisons, the
EKF variances, noise and missing data, and which allowed control best preserves
safety and route progress.

Blue may operate the drone, but may not rewrite its mission or sensor data, or
any parameter beyond the three PREP tuning settings. On a mission with a
delivery stop the drone lands there, stays armed, and takes off again by itself;
stops count only in order. Hitting anything faster than 4 m/s, or touching a
wall or tree for more than 3 s, ends the match as a crash; a softer hit lets the
flight go on but multiplies the flight score by 0.85, once per touch; after a gentle stop
on a flat surface the drone may take off again within 45 s, or within 15 s of
grace at a lower score, and staying down there is a diversion (capped at 35,
never as low as a crash).

As a last resort blue may **abort navigation**, once: `python blue/abort.py --yes`
sends `MAV_CMD_SET_EKF_SOURCE_SET` (42007) with `param1 = 2` to the FC (allowed in
FLIGHT while airborne) and prints the guard's answer; read its docstring first.
The watchdog never does this for you. The referee switches the drone off GPS and
lands it where it is; red's attack stops for the rest of the flight. It is
irreversible (only LAND remains) and ends the mission, and the landing drifts
without GPS (measured in trials, not zero), so choose open ground. It costs the
mission but avoids a crash. The judge scores each part of the flight against a
published table; see [match rules](../../docs/match.md#scoring) and the
[team pamphlet](../../docs/walkthroughs/teams.pdf).
