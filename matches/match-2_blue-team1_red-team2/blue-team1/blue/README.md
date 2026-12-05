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

## Why it is only a start

The watchdog catches the on-ramp *step* because that attack moves position while
leaving velocity honest. A **coherent walk-off** (`red/attack.py gps spoof`) moves
position and velocity together, and a barometric attack moves height; this
one-sensor check walks straight past both. That is the point: the demo shows the
shape of a detector and a response, and the kit gives you everything you need to
build one that actually holds up. Investigate the cross-sensor comparisons, the
EKF variances, noise and missing data, and which allowed control best preserves
safety and route progress.

Blue may operate the drone, but may not rewrite its parameters, mission, or sensor
data. See [match rules](../../docs/match.md) and the
[team pamphlet](../../docs/walkthroughs/teams.pdf).
