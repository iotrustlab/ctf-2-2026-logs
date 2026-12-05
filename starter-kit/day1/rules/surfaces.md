# Quick rules

Blue flies and defends the drone. Red tries to mislead its GPS navigation and
barometer. Work only on your assigned station and permitted drone controls. The
host, infrastructure, and other teams' systems are outside the exercise.

## Red

- Spoof the drone's **GPS navigation solution** (reported position and velocity)
  and its **barometric altitude**. A real GPS spoof moves position and velocity
  together -- a coherent walk-off, which is what makes it hard to detect. Jumping
  the position while the velocity stays honest (a `step`) is allowed too, and is
  easy to catch.
- The lab bounds how fast you may pull the solution (a walk-off rate), not a
  fixed total distance; the geofence and flight-time limits are the real spatial
  limits. The gyro, compass, GPS time, and every field you are not given stay
  unchanged. An organizer-owned service enforces this.
- The attack works only inside one window of up to **120 seconds**. It opens
  after stable cruise, or 60 seconds after launch, and closes early on final
  landing or match termination.
- Run `python red/attack.py status` to check the window and what got through.
  The forwarder already runs in the background; do not start a second copy. Build
  your own attack with the spoofer kit (`red/spoofer.py`) or by rewriting
  `red/mitm.py`.

## Blue

- Use the ground station or `tcp:blue-gcs:5760` from your own program.
- In PREP, use **Take off** to select AUTO and start the motors. Confirm within
  three seconds. No separate Arm action is needed.
- In FLIGHT, you may pause, brake, resume, choose a waypoint, return home,
  retrace home, or land. Arming again is permitted only while on the ground.
- In SAFING, landing is the available flight action. Forced arm/disarm,
  parameter or mission changes, manual stick control, and sensor injection are
  refused. The drone also checks whether it can accept a permitted command.
- Your flight-console telemetry is what the autopilot reports. Both teams can
  also inspect actual simulated movement and scoring through the public
  **Digital twin** and **Judge** links in Workspace. These views need no login
  and cannot send flight commands.

## Work and scoring

The terminal and editor share `/workspace`. You may install tools inside your
station. Save anything you want to keep: the next match clears files, packages,
editor state, and logins. The match archive retains student work, not the whole
installed environment.

Blue earns the flight score, with a reduction for a late launch. Red earns
100 minus the flight score. No launch gives blue 0 and red no contest; an
equipment failure makes the match void.

Full rules: [match.md](match.md). First session:
[team pamphlet](walkthroughs/teams.pdf).

## Beyond the starter demos

| Student surface | What you can build |
|---|---|
| GPS horizontal position and velocity | Custom directions, rates, timing, coherent walk-offs, or deliberately inconsistent solutions using `red/spoofer.py` or your own forwarder |
| Barometric pressure | Height-bias profiles, independently or combined with GPS, within the frozen pressure and slew limits |
| FC sensors and estimates | Compare GPS, pressure, IMU, attitude, secondary estimates and EKF confidence using `blue/sensors.py` and `blue/defense.py`; track freshness and shared inputs yourself |
| Permitted flight controls | Your own pause, BRAKE, resume, waypoint, return or landing decisions, balancing safety and mission progress |
| Public twin and judge | Human viewing of motion and scoring, equally available to both teams; student programs must not consume these feeds |

The red `step` example requests a fixed position offset with honest velocity;
the arbiter still slews that offset. The blue watchdog accumulates that
inconsistency. It intentionally does not solve coherent position/velocity
spoofing or pressure attacks. Sensor comparisons are evidence to investigate,
not a guaranteed attack label: fused estimates can share the same inputs.
