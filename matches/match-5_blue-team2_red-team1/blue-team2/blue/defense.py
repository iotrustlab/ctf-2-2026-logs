"""Blue defense v1 -- a multi-signal GPS/baro spoof detector with a careful response.

Built on the blue defense kit (defense.py) and the demo's step detector (watchdog.py).
It watches FIVE signals instead of one:

  step     position jump the GPS velocity does not explain (the demo's check;
           catches `gps step`)
  ekf_vel  EKF velocity innovation ratio: GPS velocity vs what the IMU predicts
           (a coherent walk-off has to accelerate the GPS velocity without the
           drone's accelerometers feeling it)
  ekf_pos  EKF position innovation ratio: GPS position vs the IMU prediction
  est_gap  metres between the raw GPS fix and the EKF's position estimate
  alt      change in (GPS altitude - backup AHRS2/baro altitude) from its
           normal offset, learned at the start of the flight (catches `baro`)

A signal must stay over its alarm line for PERSIST_S seconds to count (one noisy
reading does not trigger), and ALL signals must sit under their clear lines for
CLEAR_S seconds before the watchdog calls CLEAR.

Response (only with --respond):
  * horizontal alarm while in AUTO -> BRAKE; CLEAR -> AUTO again
  * altitude-only alarm            -> warn only (BRAKE does not fix a baro offset)
  * it only switches out of AUTO, and only switches back if the drone is still in
    the BRAKE it asked for -- it never fights a mode you chose in the ground station
  * it checks the heartbeat to see the mode really changed, and retries once
  * no CLEAR after HOLD_TIMEOUT_S -> rejoin AUTO (holding forever ends the round)
    and prints a hint about the manual abort. It NEVER aborts by itself.

  python blue/smartdog.py                      # observe only, one status line per second
  python blue/smartdog.py --respond            # observe + BRAKE/AUTO response
  python blue/smartdog.py --respond --quiet    # no per-second status lines
"""
import argparse
import math
import statistics
import time

try:
    from . import defense, watchdog
except ImportError:
    import defense
    import watchdog

# ---- thresholds: first guesses, tune them from a flight log --------------------
STEP_ALARM_M, STEP_CLEAR_M = 8.0, 4.0          # same as the demo
EKF_ALARM, EKF_CLEAR = 0.7, 0.35               # innovation test ratio; 1.0 = EKF rejects GPS
EST_GAP_ALARM_M, EST_GAP_CLEAR_M = 6.0, 3.0    # raw GPS vs EKF estimate
ALT_ALARM_M, ALT_CLEAR_M = 5.0, 2.5            # change from the learned GPS-vs-baro offset
PERSIST_S = 1.0          # seconds a signal must stay over its alarm line
CLEAR_S = 3.0            # seconds all signals must stay under their clear lines
BASELINE_S = 20.0        # armed seconds used to learn the normal altitude offset
STALE_S = 2.0            # a stream older than this is treated as missing, not attacked

# ---- response -----------------------------------------------------------------
HOLD_MODE, REJOIN_MODE = 'BRAKE', 'AUTO'
HOLD_TIMEOUT_S = 25.0
MODE_CONFIRM_S = 2.0
HORIZONTAL = ('step', 'ekf_vel', 'ekf_pos', 'est_gap')


class Signal:
    """One measurement with an alarm line, a lower clear line, and persistence."""

    def __init__(self, label, alarm, clear, persist=PERSIST_S):
        self.label, self.alarm, self.clear, self.persist = label, alarm, clear, persist
        self.value = None
        self.active = False
        self._over_since = None

    def update(self, now, value):
        if value is None or not math.isfinite(value):
            return                      # missing data: keep the current state
        self.value = value
        if value >= self.alarm:
            if self._over_since is None:
                self._over_since = now
            if now - self._over_since >= self.persist:
                self.active = True
        else:
            self._over_since = None
            if value <= self.clear:
                self.active = False


class SmartDefender(defense.Defender):

    def __init__(self, observer, actor, connection, respond, verbose=True):
        super().__init__(observer, actor)
        self.m = connection
        self.respond_enabled = respond
        self.verbose = verbose
        self.step = watchdog.Detector(step_m=STEP_ALARM_M, clear_m=STEP_CLEAR_M)
        self.sig = {
            'step': Signal('position jump vs GPS velocity (m)', STEP_ALARM_M, STEP_CLEAR_M, persist=0.0),
            'ekf_vel': Signal('EKF velocity innovation ratio', EKF_ALARM, EKF_CLEAR),
            'ekf_pos': Signal('EKF position innovation ratio', EKF_ALARM, EKF_CLEAR),
            'est_gap': Signal('GPS vs EKF estimate gap (m)', EST_GAP_ALARM_M, EST_GAP_CLEAR_M),
            'alt': Signal('GPS alt vs baro alt shift (m)', ALT_ALARM_M, ALT_CLEAR_M),
        }
        self.alarmed = False           # any signal active (after persistence)
        self.clear_since = None
        self.holding_since = None      # when we put the drone in HOLD_MODE
        self.gave_up = False           # timed out; no new hold until this alarm clears
        self.pending = None            # (mode, requested_at, retried)
        self.armed_since = None
        self.alt_samples = []
        self.alt_baseline = None
        self._seen = {}                # stream -> (dict object, monotonic time it changed)
        self._stale_warned = set()
        self._last_status = 0.0
        self.actions = []

    # ------------------------------------------------------------------ helpers
    def _fresh(self, name, now):
        """Return the stream's dict if it arrived within STALE_S, else None."""
        d = self.observer.latest.get(name)
        if d is None:
            return None
        obj, t = self._seen.get(name, (None, None))
        if d is not obj:
            self._seen[name] = (d, now)
            t = now
            self._stale_warned.discard(name)
        if now - t > STALE_S:
            if name not in self._stale_warned and self.observer.armed:
                self._stale_warned.add(name)
                print(f'NOTE: no new {name} reading for {STALE_S:.0f} s -- missing data, not counted as attack.',
                      flush=True)
            return None
        return d

    def _mode(self):
        return getattr(self.m, 'flightmode', None)

    def _request(self, mode, now):
        if not (self.respond_enabled and self.observer.armed):
            return False
        try:
            self.actor.set_mode(mode)
        except Exception as exc:          # never let a send error kill the watchdog
            print(f'ERROR requesting {mode}: {exc}', flush=True)
            return False
        self.pending = (mode, now, False)
        print(f'{mode} requested (checking the heartbeat to confirm).', flush=True)
        return True

    # ---------------------------------------------------------------- detection
    def detect(self, observer):
        now = time.monotonic()
        self.actions = []

        if observer.armed and self.armed_since is None:
            self.armed_since = now
        elif not observer.armed:
            self.armed_since = None

        # 1. step: the demo residual, fed only on a NEW gps fix
        g = observer.latest.get('gps')
        if g is not None and g is not self._seen.get('gps', (None,))[0]:
            if None not in (g.get('lat'), g.get('lon'), g.get('speed_ms'), g.get('course_deg')):
                c = math.radians(g['course_deg'])
                self.step.update(now, g['lat'], g['lon'],
                                 g['speed_ms'] * math.cos(c), g['speed_ms'] * math.sin(c))
                self.sig['step'].update(now, math.hypot(self.step.res_n, self.step.res_e))
        g = self._fresh('gps', now)

        # 2/3. EKF innovation ratios
        e = self._fresh('ekf', now)
        if e:
            self.sig['ekf_vel'].update(now, e.get('velocity_variance'))
            self.sig['ekf_pos'].update(now, e.get('pos_horiz_variance'))

        # 4. raw GPS vs estimate (only when both are fresh)
        if g and self._fresh('position', now):
            self.sig['est_gap'].update(now, observer.cross_check().get('gps_vs_estimate_m'))

        # 5. altitude: signed GPS-minus-baro offset, relative to its learned normal
        a = self._fresh('ahrs2', now)
        if g and a and g.get('alt_msl_m') is not None and a.get('alt_msl_m') is not None:
            diff = g['alt_msl_m'] - a['alt_msl_m']
            if self.alt_baseline is None:
                if self.armed_since is not None:
                    self.alt_samples.append(diff)
                    if now - self.armed_since >= BASELINE_S and len(self.alt_samples) >= 10:
                        self.alt_baseline = statistics.median(self.alt_samples)
                        print(f'Learned normal GPS-vs-baro altitude offset: {self.alt_baseline:+.1f} m', flush=True)
            else:
                self.sig['alt'].update(now, abs(diff - self.alt_baseline))

        self._decide(now)
        self._check_pending(now)
        self._status(now)
        return bool(self.actions)

    def _decide(self, now):
        active = [k for k, s in self.sig.items() if s.active]
        all_clear = all(s.value is None or s.value <= s.clear for s in self.sig.values()) and not active

        if active and not self.alarmed:
            self.alarmed, self.clear_since = True, None
            self.actions.append(('alarm', active))
        elif self.alarmed:
            if all_clear:
                if self.clear_since is None:
                    self.clear_since = now
                elif now - self.clear_since >= CLEAR_S:
                    self.alarmed, self.clear_since = False, None
                    self.actions.append(('clear', None))
            else:
                self.clear_since = None
            # a horizontal signal can join an altitude-only alarm later
            if self.alarmed and self.holding_since is None and not self.gave_up \
                    and any(k in HORIZONTAL for k in active):
                self.actions.append(('hold', active))

        if self.holding_since is not None and now - self.holding_since >= HOLD_TIMEOUT_S:
            self.actions.append(('timeout', None))

    def _check_pending(self, now):
        if not self.pending:
            return
        mode, t, retried = self.pending
        if self._mode() == mode:
            print(f'Confirmed: autopilot is in {mode}.', flush=True)
            self.pending = None
        elif now - t >= MODE_CONFIRM_S:
            if not retried:
                print(f'WARNING: still in {self._mode()} {MODE_CONFIRM_S:.0f} s after asking for {mode}; retrying once.',
                      flush=True)
                try:
                    self.actor.set_mode(mode)
                except Exception as exc:
                    print(f'ERROR requesting {mode}: {exc}', flush=True)
                self.pending = (mode, now, True)
            else:
                print(f'WARNING: autopilot did not accept {mode} (mode is {self._mode()}). Check the ground station.',
                      flush=True)
                self.pending = None

    def _status(self, now):
        if not self.verbose or now - self._last_status < 1.0:
            return
        self._last_status = now
        parts = []
        for k, s in self.sig.items():
            v = '-' if s.value is None else f'{s.value:.2f}'
            parts.append(f'{k}={v}{"!" if s.active else ""}')
        state = 'ALARM' if self.alarmed else 'ok'
        print(f"{time.strftime('%H:%M:%S')} {state:5} mode={self._mode()} armed={self.observer.armed} "
              + ' '.join(parts), flush=True)

    # ----------------------------------------------------------------- response
    def respond(self):
        now = time.monotonic()
        for kind, info in self.actions:
            if kind in ('alarm', 'hold'):
                if kind == 'alarm':
                    why = '; '.join(f'{self.sig[k].label} = {self.sig[k].value:.1f}' for k in info)
                    print(f'ALARM: {why}', flush=True)
                if not any(k in HORIZONTAL for k in info):
                    print('  Altitude sources disagree (barometer or GPS height spoof). BRAKE would not fix this; '
                          'not changing mode. Watch the drone\'s real height on the digital twin.', flush=True)
                    continue
                if self.gave_up:
                    print('  Already gave up holding on this alarm; staying in the mission.', flush=True)
                    continue
                mode = self._mode()
                if mode != REJOIN_MODE:
                    print(f'  Drone is in {mode}, not {REJOIN_MODE}; leaving the mode alone.', flush=True)
                    continue
                if self._request(HOLD_MODE, now):
                    self.holding_since = now
            elif kind == 'clear':
                print('CLEAR: all signals back to normal for '
                      f'{CLEAR_S:.0f} s; the spoof looks over.', flush=True)
                self.gave_up = False
                if self.holding_since is not None:
                    self.holding_since = None
                    if self._mode() == HOLD_MODE:
                        self._request(REJOIN_MODE, now)
                    else:
                        print(f'  Mode is now {self._mode()} (changed by someone else); not switching.', flush=True)
            elif kind == 'timeout':
                self.holding_since = None
                self.gave_up = True
                print(f'NO CLEAR after {HOLD_TIMEOUT_S:.0f} s: rejoining the mission (holding forever ends the round).',
                      flush=True)
                gap = self.sig['est_gap'].value
                print('  If the digital twin shows the drone heading for a wall, tree or the fence edge, the last '
                      'resort is:  python blue/abort.py --yes' + (f'   (GPS/estimate gap now {gap:.1f} m)' if gap else ''),
                      flush=True)
                if self._mode() == HOLD_MODE:
                    self._request(REJOIN_MODE, now)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--respond', action='store_true', help=f'hold with {HOLD_MODE} and rejoin with {REJOIN_MODE}')
    p.add_argument('--quiet', action='store_true', help='no per-second status line')
    a = p.parse_args()
    m, hb = defense.link(a.connection, 245)
    observer = defense.Observer(m)
    observer.armed = bool(hb.base_mode & 128)
    actor = defense.Actor(m)
    print(f'Connected to autopilot {m.target_system}/{m.target_component}; '
          + (f'{HOLD_MODE}/{REJOIN_MODE} response enabled' if a.respond else 'observe only'), flush=True)
    SmartDefender(observer, actor, m, a.respond, verbose=not a.quiet).run()


if __name__ == '__main__':
    main()
