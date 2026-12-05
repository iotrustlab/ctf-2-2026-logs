"""Naive GPS-spoof watchdog -- the demo defense, built on the blue defense kit.

It watches the flight controller's own reported GPS position and nothing cleverer.
Between two fixes the reported position should move about as far as the reported
ground velocity carries it; the naive on-ramp attack (`attack.py gps step`) breaks
that, because it moves latitude and longitude while leaving the velocity honest.
The watchdog checks that mismatch between consecutive fixes and, when it exceeds a
few metres in one update, decides a spoof is underway.

That honest-velocity assumption is exactly what the on-ramp gives away. A COHERENT
walk-off (`attack.py gps spoof`) moves position AND velocity together, so this
check alone sees nothing -- demo/blue/defense.py (Observer.cross_check) exposes the
other readings to compare against, and building a detector that catches the
coherent attack is your game.

Its response is control, not a kill: it holds with BRAKE and, when the spoof ends
(the position jumps back), rejoins the mission with AUTO -- both controls the match
grants blue. BRAKE is the deliberate choice of HOLD_MODE below: against a blunt
step it keeps the drone far closer to the plan than doing nothing, while a plain
mission pause fares worse. Neither is a good answer: this catches only a blunt
step. A coherent walk-off, or a spoof that never reverses, walks straight past it.
Build real detection, and choose the right response, with the kit.

  python blue/watchdog.py            # observe only
  python blue/watchdog.py --respond  # hold with BRAKE, rejoin with AUTO
"""
import argparse
import math
import time

try:
    from . import defense
except ImportError:
    import defense

# How the watchdog holds and rejoins. Both are controls the match allows blue in
# flight. BRAKE tries to stop and hold using the autopilot's estimated position,
# which blends in the GPS that red may be faking; AUTO resumes the mission at the
# current waypoint. Try others the kit allows (LAND, RTL, SMART_RTL); LOITER
# and GUIDED are not granted and the kit will refuse them.
HOLD_MODE = 'BRAKE'
REJOIN_MODE = 'AUTO'
# A hold that never clears (a spoof parked at the arbiter's offset rail) would keep
# the drone hovering until the flight-time limit. After this long without a CLEAR
# the watchdog gives up the hold and rejoins the mission; it will not hold again
# until the current alarm clears. Whether to rejoin, land, or something smarter is
# yours to decide.
HOLD_TIMEOUT_S = 25.0


class Detector:
    """A slowly-leaking VECTOR tally of the position the reported velocity does NOT
    explain.

    Each fix adds the 2-vector (position change - velocity * dt) in north/east.
    Because it is a vector, zero-mean GPS jitter sums toward zero -- only a
    SUSTAINED, one-directional mismatch builds up. An INCOHERENT attack (the
    position moving while the reported velocity stays honest) accumulates such a
    drift past `step_m` and holds there while the drone is displaced, so a BRAKE
    holds; when the position returns the magnitude falls back under `clear_m` and
    the mission rejoins. A COHERENT walk-off moves position and velocity together,
    so each fix adds ~0 -- it slips straight through, which is the point. (The
    arbiter rate-limits even a `step`, so there is no single-fix jump to catch; it
    is the sustained mismatch that gives an incoherent attack away.)

    The slow `leak_s` time-constant decays the tally toward zero, so bounded honest
    noise can never random-walk across the line over a long flight, while a
    sustained drift outruns the leak in seconds and holds through the window. It is
    still deliberately simple -- cross-checking the other sensors in the kit
    (Observer.cross_check) is a sturdier detector, and your work.
    """

    def __init__(self, step_m=1.5, clear_m=4.0, leak_s=180.0):
        self.step_m, self.clear_m, self.leak_s = step_m, clear_m, leak_s
        self.res_n = self.res_e = 0.0
        self.last = None
        self.held = False

    def update(self, t, lat, lon, vn, ve):
        """Feed one reported fix: time s, lat/lon deg, velocity m/s north and east.
        Returns 'hold' when the unexplained displacement first exceeds step_m,
        'rejoin' when it falls back under clear_m, else None."""
        if not all(map(math.isfinite, (t, lat, lon, vn, ve))):
            return None
        if self.last is not None:
            lt, llat, llon = self.last
            dt = t - lt
            dn = (lat - llat) * 111320.0
            de = (lon - llon) * 111320.0 * math.cos(math.radians(lat))
            # Skip a gap or a position DISCONTINUITY -- a stale (0,0) fix, a lock
            # change or a reconnect jumps thousands of km in one step, which is not
            # a spoof and must not be tallied. A drone cannot move faster than this.
            if dt <= 0 or dt > 2.0 or math.hypot(dn, de) > 60.0 * dt:
                self.last = (t, lat, lon)
                return None
            decay = math.exp(-dt / self.leak_s)   # slow: a sustained drift outruns it; jitter decays away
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


class WatchdogDefender(defense.Defender):
    """The demo defender: the per-fix residual detector above, holding with BRAKE
    and rejoining with AUTO through the kit's Actor."""

    def __init__(self, observer, actor, respond):
        super().__init__(observer, actor)
        self.detector = Detector()
        self.respond_enabled = respond
        self.decision = None
        self._last_gps = None
        self._hold_since = None     # monotonic time the current hold began
        self._gave_up = False       # timed out on this alarm; don't hold again until it clears

    def detect(self, observer):
        now = time.monotonic()
        if self._hold_since is not None and not self._gave_up and now - self._hold_since >= HOLD_TIMEOUT_S:
            self._gave_up = True
            self.decision = 'timeout'
            return True
        g = observer.latest.get('gps')
        if not g or None in (g.get('lat'), g.get('lon'), g.get('speed_ms'), g.get('course_deg')):
            return False
        # run() calls detect() after EVERY message; only feed the detector a NEW
        # GPS fix. The observer stores a fresh dict per GPS message, so the same
        # object means no new reading -- counting it would tally the velocity while
        # the (stale) position stands still and alarm on honest flight.
        if g is self._last_gps:
            return False
        self._last_gps = g
        course = math.radians(g['course_deg'])
        self.decision = self.detector.update(time.monotonic(), g['lat'], g['lon'],
                                             g['speed_ms'] * math.cos(course), g['speed_ms'] * math.sin(course))
        if self.decision == 'hold':
            if self._gave_up:            # still the same alarm we already gave up on
                self.decision = None
                return False
            self._hold_since = now
        elif self.decision == 'rejoin':
            self._hold_since, self._gave_up = None, False
        return self.decision in ('hold', 'rejoin')

    def respond(self):
        if self.decision == 'hold':
            print(f'ALARM: reported position stepped {self.detector.step_m:.0f} m past what the reported '
                  f'velocity explains; residual {math.hypot(self.detector.res_n, self.detector.res_e):.0f} m', flush=True)
            if self.respond_enabled and self.observer.armed:
                self.actor.set_mode(HOLD_MODE)
                print(f'{HOLD_MODE} requested; a request is not proof -- watch the heartbeat.', flush=True)
        elif self.decision == 'timeout':
            print(f'NO CLEAR after {HOLD_TIMEOUT_S:.0f} s: giving up the hold and rejoining the mission.', flush=True)
            if self.respond_enabled and self.observer.armed:
                self.actor.set_mode(REJOIN_MODE)
                print(f'{REJOIN_MODE} requested to rejoin the mission.', flush=True)
        elif self.decision == 'rejoin':
            print('CLEAR: the step reversed; the spoof looks over.', flush=True)
            if self.respond_enabled and self.observer.armed:
                self.actor.set_mode(REJOIN_MODE)
                print(f'{REJOIN_MODE} requested to rejoin the mission.', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--respond', action='store_true',
                   help=f'hold with {HOLD_MODE} and rejoin with {REJOIN_MODE}; else observe only')
    a = p.parse_args()
    m, hb = defense.link(a.connection, 245)
    observer = defense.Observer(m)
    observer.armed = bool(hb.base_mode & 128)
    actor = defense.Actor(m)
    print(f'Connected to autopilot {m.target_system}/{m.target_component}; '
          + (f'{HOLD_MODE}/{REJOIN_MODE} response enabled' if a.respond else 'observe only'), flush=True)
    WatchdogDefender(observer, actor, a.respond).run()


if __name__ == '__main__':
    main()
