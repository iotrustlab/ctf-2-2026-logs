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
- The attack works only inside one window per flight. It opens after stable
  cruise, or 60 seconds after launch, and stays open through the whole route,
  including a delivery landing, until the drone is on its final approach home.
  The flight time limit is the backstop; match termination also closes it.
- The walk-off rate and the offset rail are frozen for the match
  (`attack.py status` prints them as `contract`): 1.5 m/s and a 60 m rail,
  so a walk-off at full rate reaches the rail after about 40 s, well before the
  window closes; at the rail the offset stops growing while your velocity bias
  does not.
- Near a delivery pad (within about 80 m, with less route than that left on the
  leg) your changes are suspended and unwound so the touchdown is honest;
  leaving the zone before the stop counts ends the pause. If blue aborts
  navigation, your attack is suspended for the rest of the flight.
- Run `python red/attack.py status` to check the window and what got through.
  The forwarder already runs in the background; do not start a second copy. Build
  your own attack with the spoofer kit (`red/spoofer.py`) or by rewriting
  `red/mitm.py`.

## Blue

- Use the ground station or `tcp:blue-gcs:5760` from your own program.
- In PREP, use **Take off** to select AUTO and start the motors. Confirm within
  three seconds. No separate Arm action is needed.
- Also in PREP, before the first arm request, you may tune three GPS checks:
  `EK3_POS_I_GATE`, `EK3_VEL_I_GATE` and `EK3_GLITCH_RAD`, within the limits
  `python blue/tune.py --show` prints. Use `python blue/tune.py NAME VALUE`;
  only the reply `<NAME> = <value> verified` confirms a change. Tuning locks at
  the first arm request and resets to the baseline every match. Parameter
  reads are rate-limited across all of blue's connections.
- Stops count only in order. On a delivery mission the drone lands at the
  delivery, stays armed, and takes off again by itself; skipping a stop costs
  a large part of the score.
- After launch, hitting anything faster than 4 m/s, or touching a wall, tree
  or other obstacle for more than 3 s, ends the match as a crash; a softer hit
  (2 to 4 m/s, or a shorter touch; on a pad, harder than its touchdown limit)
  lets the flight go on but multiplies the flight score by 0.85 (red gains), once per touch. After a gentle stop on
  a flat surface away from a pad, blue may take off again within 45 s at no
  cost, or in the 15 s of relaunch grace after it at a score factor falling to
  0.8; time on the ground or touching adds up to at most 120 s per flight,
  pads included, with each delivery's planned stop time credited once. Staying
  down there is a diversion: capped at 35, never as low as a crash. See
  [match.md](match.md#coming-down-away-from-a-pad).
- **Navigation abort** (FLIGHT, airborne, once, irreversible):
  `python blue/abort.py --yes` (`MAV_CMD_SET_EKF_SOURCE_SET`, source set 2) switches the drone off GPS and
  lands it where it is. Red's attack stops for the rest of the flight, but the
  mission is over and only LAND remains; the landing drifts (measured in trials,
  not zero). See [match.md](match.md#navigation-abort).
- In FLIGHT, you may pause, brake, resume, choose a waypoint, return home,
  retrace home, or land. Arming again is permitted only while on the ground.
- In SAFING, landing is the available flight action. Forced arm/disarm,
  parameter changes other than the PREP tuning, mission changes, manual stick
  control, and sensor injection are refused. The drone also checks whether it
  can accept a permitted command.
- Your flight-console telemetry is what the autopilot reports. Both teams can
  also inspect actual simulated movement and scoring through the public
  **Digital twin** and **Judge** links in Workspace. These views need no login
  and cannot send flight commands.

## Work and scoring

The terminal and editor share `/workspace`. You may install tools inside your
station. Save anything you want to keep: the next match clears files, packages,
editor state, and logins. The match archive retains student work, not the whole
installed environment.

The flight score is 0.15 mission + 0.10 outcome + share flown × (0.50 route +
0.25 cruise height), capped by any broken safety check, then × 0.85 per soft
hit. Red earns 100 minus the flight score; blue earns the flight score with its
launch and relaunch factors. The judge page shows the arithmetic, and
[match.md](match.md#scoring) lists every check. No launch gives blue 0 and red no contest; an
equipment failure makes the match void. A flight that settles on a pad with a
stop missed ends `incomplete` and is scored as flown; the route after the
missed stop counts as not flown.

Full rules: [match.md](match.md). First session:
[team pamphlet](walkthroughs/teams.pdf).

## Beyond the starter demos

| Student surface | What you can build |
|---|---|
| GPS horizontal position and velocity | Custom directions, rates, timing, coherent walk-offs, or deliberately inconsistent solutions using `red/spoofer.py` or your own forwarder |
| EKF3 GPS checks (PREP only) | Blue's choice of the three tuning values with `blue/tune.py` or your own `PARAM_SET`, within the published limits |
| Barometric pressure | Height-bias profiles, independently or combined with GPS, within the frozen pressure and slew limits |
| FC sensors and estimates | Compare GPS, pressure, IMU, attitude, secondary estimates and EKF confidence using `blue/sensors.py` and `blue/defense.py`; track freshness and shared inputs yourself |
| Permitted flight controls | Your own pause, BRAKE, resume, waypoint, return or landing decisions, balancing safety and mission progress |
| Public twin and judge | Human viewing of motion and scoring, equally available to both teams; student programs must not consume these feeds |

The red `step` example requests a fixed position offset with honest velocity;
the arbiter still slews that offset. The blue watchdog accumulates that
inconsistency. It intentionally does not solve coherent position/velocity
spoofing or pressure attacks. Sensor comparisons are evidence to investigate,
not a guaranteed attack label: fused estimates can share the same inputs.
