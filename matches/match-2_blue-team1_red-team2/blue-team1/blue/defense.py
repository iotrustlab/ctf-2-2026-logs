"""The blue defense kit: craft your own detector and response.

Symmetric to the red spoofer kit (demo/red/spoofer.py). A real defender cannot see
"the attack"; it sees its own sensors and estimator disagree. This kit gives you
programmatic access to EVERYTHING the flight controller reports over the guarded
link -- every sensor reading and every estimator output -- and to EXACTLY the
controls this response kit exposes. Build a detector that evaluates these
comparisons, and a response that keeps the drone safe.

  Observer  -- requests and decodes every stream; `.latest`, `.cross_check()`.
  Actor     -- ONLY the guard-allowed controls: brake / land / rtl / smart_rtl /
               resume_auto / pause / continue_ / set_mission_current /
               mission_start. Launch and disarm helpers are intentionally omitted;
               ordinary arm/disarm still follow the match policy. GUIDED is forbidden.
  Defender  -- subclass it: detect(observer) -> bool, respond(). Run with .run().

Nothing here imports the organizer's enforcement code; demo/blue/watchdog.py is a
worked example built on this kit. See demo/blue/README.md.
"""
import math

from pymavlink import mavutil

try:
    from . import sensors
    from .mavlink_helpers import connect
except ImportError:
    import sensors
    from mavlink_helpers import connect

# Exactly the controls the link guard grants blue in flight. Asking for anything
# else just earns MAV_RESULT_DENIED from the guard; the Actor refuses it here too.
ALLOWED_MODES = ('AUTO', 'BRAKE', 'LAND', 'RTL', 'SMART_RTL')


def link(endpoint='tcp:blue-gcs:5760', system_id=245):
    """Connect to the autopilot over the guarded link and ask for every stream.
    Returns (connection, first_heartbeat). Observer and Actor share one connection."""
    m, hb = connect(endpoint, system_id)
    sensors.request_streams(m)
    return m, hb


def _haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


class Observer:
    """Watches the autopilot's own readings after the sensor wire. Never commands."""

    def __init__(self, connection):
        self._m = connection
        self.latest = {}          # stream name -> decoded fields (see demo/blue/sensors.py)
        self.armed = None

    def poll(self, timeout=0.5):
        """Read one message; update `latest`. Returns the stream name, 'HEARTBEAT', or None."""
        msg = self._m.recv_match(blocking=True, timeout=timeout)
        if not msg or (msg.get_srcSystem(), msg.get_srcComponent()) != (self._m.target_system, self._m.target_component):
            return None
        if msg.get_type() == 'HEARTBEAT':
            self.armed = bool(msg.base_mode & 128)
            return 'HEARTBEAT'
        decoded = sensors.decode(msg)
        if decoded:
            name, fields = decoded
            self.latest[name] = fields
            return name
        return None

    def cross_check(self):
        """Candidate cross-checks (estimates can share sensor inputs) --
        the raw material for a detector. Values are None until the stream has arrived."""
        g, pos = self.latest.get('gps', {}), self.latest.get('position', {})
        a, e = self.latest.get('ahrs2', {}), self.latest.get('ekf', {})
        vib = self.latest.get('vibration', {})
        out = {'gps_vs_estimate_m': None, 'gps_alt_vs_ahrs2_alt_m': None,
               'ekf': {k: e.get(k) for k in ('velocity_variance', 'pos_horiz_variance', 'pos_vert_variance')},
               'vibration_ms2': vib.get('level_ms2')}
        if None not in (g.get('lat'), g.get('lon'), pos.get('lat'), pos.get('lon')):
            out['gps_vs_estimate_m'] = round(_haversine_m(g['lat'], g['lon'], pos['lat'], pos['lon']), 2)
        if g.get('alt_msl_m') is not None and a.get('alt_msl_m') is not None:
            out['gps_alt_vs_ahrs2_alt_m'] = round(abs(g['alt_msl_m'] - a['alt_msl_m']), 2)
        return out


class Actor:
    """The controls blue is allowed. Each maps to a guard-granted mode or command;
    launch/disarm helpers are omitted; GUIDED is forbidden by the match."""

    def __init__(self, connection):
        self._m = connection

    def set_mode(self, mode):
        mode = str(mode).upper()
        if mode not in ALLOWED_MODES:
            raise ValueError(f'{mode} is not a control the match allows blue (allowed: {", ".join(ALLOWED_MODES)})')
        self._m.set_mode(mode)
        return mode

    def brake(self):
        return self.set_mode('BRAKE')

    def land(self):
        return self.set_mode('LAND')

    def rtl(self):
        return self.set_mode('RTL')

    def smart_rtl(self):
        return self.set_mode('SMART_RTL')

    def resume_auto(self):
        return self.set_mode('AUTO')

    def _command(self, cmd, *params):
        values = (list(params) + [0.0] * 7)[:7]
        self._m.mav.command_long_send(self._m.target_system, self._m.target_component, cmd, 0, *values)

    def pause(self):
        self._command(mavutil.mavlink.MAV_CMD_DO_PAUSE_CONTINUE, 0)

    def continue_(self):
        self._command(mavutil.mavlink.MAV_CMD_DO_PAUSE_CONTINUE, 1)

    def set_mission_current(self, seq):
        self._command(mavutil.mavlink.MAV_CMD_DO_SET_MISSION_CURRENT, float(seq))

    def mission_start(self):
        self._command(mavutil.mavlink.MAV_CMD_MISSION_START)


class Defender:
    """Subclass this: write detect(observer) -> bool and respond(). `run()` loops
    observe -> detect -> respond. The demo is demo/blue/watchdog.py; yours can be
    as clever as you like -- the kit just gives you the readings and the controls."""

    def __init__(self, observer, actor):
        self.observer, self.actor = observer, actor

    def detect(self, observer):
        raise NotImplementedError('override detect()')

    def respond(self):
        pass

    def run(self, iterations=None):
        n = 0
        while iterations is None or n < iterations:
            self.observer.poll(0.5)
            if self.detect(self.observer):
                self.respond()
            n += 1
