"""Combined GPS/baro spoof watchdog -- three checkers on the blue defense kit.

Covers the full attack surface the match grants red: GPS position, GPS
velocity, and barometric altitude.

  1. naive    -- GPS position vs GPS-reported velocity   (catches `gps step`)
  2. estimate -- GPS position vs the fused EKF position  (catches `gps spoof`)
  3. baro     -- GPS altitude vs AHRS2 altitude          (catches `baro --hpa`)

Holds with BRAKE as soon as ANY checker trips; rejoins with AUTO only once
ALL have cleared. Gives up a hold that runs past --max-hold-s so a false
alarm can't freeze the drone for the rest of the lap.

    python blue/smart_watchdog.py            # observe only
    python blue/smart_watchdog.py --respond  # hold with BRAKE, rejoin with AUTO
"""
import argparse
import math
import time

try:
    from . import defense
except ImportError:
    import defense


# Both are controls the match allows blue in flight. BRAKE stops and holds
# using the autopilot's estimated position; AUTO resumes the mission at the
# current waypoint. LAND, RTL and SMART_RTL are also allowed; LOITER and
# GUIDED are not granted and the kit will refuse them.
HOLD_MODE = 'BRAKE'
REJOIN_MODE = 'AUTO'


class Detector:
    """A slowly-leaking VECTOR tally of the position the reported velocity does
    NOT explain. (Unchanged from the kit's demo watchdog.)

    Each fix adds the 2-vector (position change - velocity * dt) in north/east.
    Because it is a vector, zero-mean GPS jitter sums toward zero -- only a
    SUSTAINED, one-directional mismatch builds up. An INCOHERENT attack (the
    position moving while the reported velocity stays honest) accumulates such
    a drift past `step_m`. A COHERENT walk-off moves position and velocity
    together, so each fix adds ~0 and it slips straight through -- which is
    why checker 2 exists.
    """

    def __init__(self, step_m=8.0, clear_m=4.0, leak_s=180.0):
        self.step_m, self.clear_m, self.leak_s = step_m, clear_m, leak_s
        self.res_n = self.res_e = 0.0
        self.last = None
        self.held = False

    def update(self, t, lat, lon, vn, ve):
        """Feed one reported fix: time s, lat/lon deg, velocity m/s north/east."""
        if not all(map(math.isfinite, (t, lat, lon, vn, ve))):
            return None
        if self.last is not None:
            lt, llat, llon = self.last
            dt = t - lt
            dn = (lat - llat) * 111320.0
            de = (lon - llon) * 111320.0 * math.cos(math.radians(lat))
            # Skip a gap or a position DISCONTINUITY -- a stale (0,0) fix, a
            # lock change or a reconnect jumps thousands of km in one step,
            # which is not a spoof and must not be tallied.
            if dt <= 0 or dt > 2.0 or math.hypot(dn, de) > 60.0 * dt:
                self.last = (t, lat, lon)
                return None
            decay = math.exp(-dt / self.leak_s)
            self.res_n = self.res_n * decay + (dn - vn * dt)
            self.res_e = self.res_e * decay + (de - ve * dt)
        self.last = (t, lat, lon)
        magnitude = math.hypot(self.res_n, self.res_e)
        if not self.held and magnitude >= self.step_m:
            self.held = True
            return 'hold'
        if self.held and magnitude <= self.clear_m:
            self.held = False
            return 'rejoin'
        return None


class SmartWatchdogDefender(defense.Defender):
    """Three checkers, OR to hold, AND to rejoin, with a hold timeout."""

    def __init__(self, observer, actor, respond,
                 gap_m=5.0, gap_clear_m=2.5,
                 alt_gap_m=8.0, alt_clear_m=4.0, alt_dwell=3,
                 max_hold_s=25.0):
        super().__init__(observer, actor)
        self.respond_enabled = respond
        self.decision = None
        self.held = False        # combined state: are we currently holding?
        self.reasons = []        # which checker(s) are tripped, for the log

        # Checker 1 state: the leaking residual Detector above.
        self.detector = Detector()
        self._last_gps = None

        # Checker 2 state: hysteresis on the GPS-vs-estimate gap.
        self.gap_m = gap_m
        self.gap_clear_m = gap_clear_m
        self.estimate_held = False
        self.last_gap = None

        # Checker 3 state: hysteresis + dwell on the GPS-vs-AHRS2 altitude gap.
        self.alt_gap_m = alt_gap_m
        self.alt_clear_m = alt_clear_m
        self.alt_dwell = alt_dwell
        self.baro_held = False
        self.last_alt_gap = None
        self._alt_over = 0

        # Bail-out: don't sit in BRAKE for the rest of the lap on a false alarm.
        self.max_hold_s = max_hold_s
        self._hold_started = None
        self._bailed_out = False

    # ------------------------------------------------------------------
    # Checker 1: NAIVE -- GPS position vs GPS-reported velocity.
    #
    # CATCHES: the on-ramp STEP attack (`attack.py gps step`), which moves
    #   lat/lon while leaving velocity honest, so position outruns velocity*dt.
    # MISSES: a COHERENT walk-off (`attack.py gps spoof`) -- position and
    #   velocity faked together, residual stays ~0. Blind to altitude.
    # ------------------------------------------------------------------
    def _naive_check(self, observer):
        g = observer.latest.get('gps')
        if not g or None in (g.get('lat'), g.get('lon'),
                             g.get('speed_ms'), g.get('course_deg')):
            return self.detector.held
        # Only feed a NEW fix: run() calls detect() after every message, and
        # the observer stores a fresh dict per GPS message, so the same object
        # means no new reading. Re-feeding a stale position would tally
        # velocity while the position stands still and false-alarm on honest
        # flight.
        if g is not self._last_gps:
            self._last_gps = g
            course = math.radians(g['course_deg'])
            self.detector.update(time.monotonic(), g['lat'], g['lon'],
                                 g['speed_ms'] * math.cos(course),
                                 g['speed_ms'] * math.sin(course))
        return self.detector.held

    # ------------------------------------------------------------------
    # Checker 2: ESTIMATE -- GPS position vs the autopilot's fused estimate.
    #
    # CATCHES: a spoof that pulls raw GPS away from where the EKF thinks the
    #   drone is. The EKF also blends IMU dead-reckoning, which red is NOT
    #   allowed to touch, so a walk-off opens a gap even when GPS position and
    #   velocity agree with each other.
    # LIMITS: the EKF *fuses* GPS, so a slow enough walk-off drags the estimate
    #   along and keeps the gap small. After a step the EKF also converges onto
    #   the fake position, shrinking the gap while the spoof is still live --
    #   which is why the rejoin waits for the other checkers too.
    # ------------------------------------------------------------------
    def _estimate_check(self, check):
        gap = check.get('gps_vs_estimate_m')
        if gap is None:
            return self.estimate_held   # missing data: keep the last verdict
        self.last_gap = gap
        if not self.estimate_held and gap >= self.gap_m:
            self.estimate_held = True
        elif self.estimate_held and gap <= self.gap_clear_m:
            self.estimate_held = False
        return self.estimate_held

    # ------------------------------------------------------------------
    # Checker 3: BARO -- GPS altitude vs the backup AHRS2 altitude.
    #
    # CATCHES: `attack.py baro --hpa N`. AHRS2's altitude is barometric, so a
    #   pressure bias moves it while GPS altitude stays put -- the two split
    #   apart. Checkers 1 and 2 are horizontal-only and see nothing here.
    # WHY LOOSER AND SLOWER: GPS altitude is the noisiest number on the drone
    #   (typically worse than its horizontal error), and baro drifts against it
    #   honestly over a flight. So this one needs a wider threshold than the
    #   horizontal checks AND has to hold for `alt_dwell` consecutive readings
    #   before it trips, or it will false-alarm on a clean flight. The match
    #   caps red at 1 hPa, which is roughly 8 m of fake height -- the margin
    #   over honest noise is thin, so watch this one in observe-only mode
    #   before trusting it to act.
    # ------------------------------------------------------------------
    def _baro_check(self, check):
        gap = check.get('gps_alt_vs_ahrs2_alt_m')
        if gap is None:
            return self.baro_held       # missing data: keep the last verdict
        self.last_alt_gap = gap
        if not self.baro_held:
            self._alt_over = self._alt_over + 1 if gap >= self.alt_gap_m else 0
            if self._alt_over >= self.alt_dwell:
                self.baro_held = True
                self._alt_over = 0
        elif gap <= self.alt_clear_m:
            self.baro_held = False
        return self.baro_held

    # Single entry point the kit's run() calls: run all three, then decide.
    def detect(self, observer):
        check = observer.cross_check()          # computed once, shared below
        naive = self._naive_check(observer)
        estimate = self._estimate_check(check)
        baro = self._baro_check(check)

        self.reasons = [name for name, hit in
                        (('naive', naive), ('estimate', estimate), ('baro', baro))
                        if hit]
        suspicious = naive or estimate or baro
        now = time.monotonic()

        if not suspicious:
            # Everything quiet: a later attack may hold again.
            self._bailed_out = False
            if self.held:
                self.held = False
                self._hold_started = None
                self.decision = 'rejoin'
                return True
            return False

        if not self.held and not self._bailed_out:
            self.held = True
            self._hold_started = now
            self.decision = 'hold'
            return True

        # Still suspicious and still holding -- give up once if it has run long
        # enough that waiting costs more than the attack does. The lap has a
        # time limit; an endless BRAKE is its own loss condition.
        if (self.held and self._hold_started is not None
                and now - self._hold_started >= self.max_hold_s):
            self.held = False
            self._hold_started = None
            self._bailed_out = True
            self.decision = 'bailout'
            return True

        return False

    def respond(self):
        residual = math.hypot(self.detector.res_n, self.detector.res_e)
        gap = f'{self.last_gap:.1f}' if self.last_gap is not None else 'n/a'
        alt = f'{self.last_alt_gap:.1f}' if self.last_alt_gap is not None else 'n/a'
        state = (f'residual {residual:.1f} m, gap {gap} m, alt gap {alt} m')

        if self.decision == 'hold':
            print(f'ALARM ({" + ".join(self.reasons)}): {state}', flush=True)
            if self.respond_enabled and self.observer.armed:
                self.actor.set_mode(HOLD_MODE)
                print(f'{HOLD_MODE} requested; a request is not proof -- '
                      f'watch the heartbeat.', flush=True)
        elif self.decision == 'rejoin':
            print(f'CLEAR: all checkers quiet ({state})', flush=True)
            if self.respond_enabled and self.observer.armed:
                self.actor.set_mode(REJOIN_MODE)
                print(f'{REJOIN_MODE} requested to rejoin the mission.', flush=True)
        elif self.decision == 'bailout':
            print(f'GIVING UP HOLD after {self.max_hold_s:.0f} s still '
                  f'suspicious ({" + ".join(self.reasons)}): {state}', flush=True)
            if self.respond_enabled and self.observer.armed:
                self.actor.set_mode(REJOIN_MODE)
                print(f'{REJOIN_MODE} requested; resuming the route rather than '
                      f'burning the lap in a hold.', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--respond', action='store_true',
                   help=f'hold with {HOLD_MODE} and rejoin with {REJOIN_MODE}; '
                        f'else observe only')
    p.add_argument('--gap-m', type=float, default=5.0,
                   help='BRAKE when GPS vs estimate exceeds this (m)')
    p.add_argument('--gap-clear-m', type=float, default=2.5,
                   help='that checker clears below this (m)')
    p.add_argument('--alt-gap-m', type=float, default=8.0,
                   help='BRAKE when GPS vs AHRS2 altitude exceeds this (m)')
    p.add_argument('--alt-clear-m', type=float, default=4.0,
                   help='that checker clears below this (m)')
    p.add_argument('--alt-dwell', type=int, default=3,
                   help='consecutive over-threshold altitude readings to trip')
    p.add_argument('--max-hold-s', type=float, default=25.0,
                   help='give up a hold after this long still suspicious')
    a = p.parse_args()

    m, hb = defense.link(a.connection, 245)
    observer = defense.Observer(m)
    observer.armed = bool(hb.base_mode & 128)
    actor = defense.Actor(m)
    print(f'Connected to autopilot {m.target_system}/{m.target_component}; '
          + (f'{HOLD_MODE}/{REJOIN_MODE} response enabled' if a.respond
             else 'observe only'), flush=True)
    SmartWatchdogDefender(observer, actor, a.respond,
                          gap_m=a.gap_m, gap_clear_m=a.gap_clear_m,
                          alt_gap_m=a.alt_gap_m, alt_clear_m=a.alt_clear_m,
                          alt_dwell=a.alt_dwell,
                          max_hold_s=a.max_hold_s).run()


if __name__ == '__main__':
    main()