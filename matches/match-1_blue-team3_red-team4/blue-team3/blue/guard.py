"""guard.py -- team3 blue: monitor every stream, distrust GPS and baro, keep the mission flying.

Why no BRAKE: every mode blue may use (AUTO/BRAKE/LAND/RTL/SMART_RTL) navigates on the same
EKF estimate that the spoofed GPS/baro feed. Braking cannot undo an offset; it only stalls the
mission and adds tilt. So the response is: stay in AUTO, re-request AUTO if the vehicle leaves
it unexpectedly, and log evidence.

Detection uses only unspoofable sensors as reference: RAW_IMU accel rotated by ATTITUDE
(gyro/compass). Over a sliding window, the change in GPS velocity should equal the integral of
inertial acceleration; GPS position change should equal the integral of GPS velocity (step
check); baro height change should equal the double integral of vertical acceleration.

    python blue/guard.py --log /workspace/guard.jsonl            # monitor + keep AUTO
    python blue/guard.py --no-enforce                              # monitor only
"""
import argparse, collections, json, math, sys, time
from pymavlink import mavutil
import defense

G = 9.80665
STREAMS = {'RAW_IMU': 10, 'ATTITUDE': 10, 'GPS_RAW_INT': 5, 'GLOBAL_POSITION_INT': 5,
           'SCALED_PRESSURE': 5, 'EKF_STATUS_REPORT': 2, 'MISSION_CURRENT': 2,
           'NAV_CONTROLLER_OUTPUT': 2, 'VFR_HUD': 2, 'AHRS2': 2}
WIN = 6.0  # seconds


def req(m, streams):
    for name, hz in streams.items():
        m.mav.command_long_send(m.target_system, m.target_component,
                                mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, 0,
                                getattr(mavutil.mavlink, 'MAVLINK_MSG_ID_' + name), int(1e6 / hz),
                                0, 0, 0, 0, 0)


def body_to_ned(r, p, y, v):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    x, yy, z = v
    return (cp * cy * x + (sr * sp * cy - cr * sy) * yy + (cr * sp * cy + sr * sy) * z,
            cp * sy * x + (sr * sp * sy + cr * cy) * yy + (cr * sp * sy - sr * cy) * z,
            -sp * x + sr * cp * yy + cr * cp * z)


def baro_alt(hpa):
    return 44330.0 * (1 - (hpa / 1013.25) ** 0.190295)


class Guard:
    def __init__(self, m, enforce, log):
        self.m, self.enforce, self.log = m, enforce, log
        self.actor = defense.Actor(m)
        self.att = None; self.mode = None; self.armed = None
        self.hist = collections.deque()  # (t, vn, ve, vd_ins_int..., ) samples
        self.vin = [0.0, 0.0, 0.0]        # integrated inertial velocity (free-running, reset by window)
        self.last_imu_t = None
        self.gps = collections.deque()     # (t, n, e, vn, ve)
        self.baro = collections.deque()    # (t, h)
        self.ins = collections.deque()     # (t, vin_n, vin_e, vin_d, pin_d)
        self.pin_d = 0.0
        self.lat0 = None
        self.latest = {}
        self.alarm = {}
        self.last_auto_req = 0
        self.wanted_mode = 'AUTO'
        self.mission_seq = None; self.mission_total = None

    def ne(self, lat, lon):
        if self.lat0 is None:
            self.lat0, self.lon0 = lat, lon
        return ((lat - self.lat0) * 111320.0, (lon - self.lon0) * 111320.0 * math.cos(math.radians(self.lat0)))

    @staticmethod
    def _at(dq, t):
        for s in dq:
            if s[0] >= t:
                return s
        return None

    def handle(self, msg):
        t = time.monotonic(); typ = msg.get_type()
        if typ == 'HEARTBEAT':
            if msg.type == mavutil.mavlink.MAV_TYPE_GCS:
                return
            self.mode = mavutil.mode_string_v10(msg); self.armed = bool(msg.base_mode & 128)
        elif typ == 'ATTITUDE':
            self.att = (msg.roll, msg.pitch, msg.yaw)
            self.latest['tilt'] = math.degrees(math.acos(max(-1, min(1, math.cos(msg.roll) * math.cos(msg.pitch)))))
        elif typ == 'RAW_IMU' and self.att:
            f = [v * G / 1000.0 for v in (msg.xacc, msg.yacc, msg.zacc)]
            a = list(body_to_ned(*self.att, f)); a[2] += G
            if self.last_imu_t is not None:
                dt = min(0.5, t - self.last_imu_t)
                for i in range(3):
                    self.vin[i] += a[i] * dt
                self.pin_d += self.vin[2] * dt
            self.last_imu_t = t
            self.ins.append((t, *self.vin, self.pin_d))
            self.latest['acc_ned'] = [round(x, 2) for x in a]
        elif typ == 'GPS_RAW_INT' and msg.fix_type >= 3:
            n, e = self.ne(msg.lat / 1e7, msg.lon / 1e7)
            spd = msg.vel / 100.0 if msg.vel != 65535 else 0.0
            cog = math.radians(msg.cog / 100.0) if msg.cog != 65535 else 0.0
            self.gps.append((t, n, e, spd * math.cos(cog), spd * math.sin(cog), msg.alt / 1000.0))
            self.latest['gps_ne'] = (round(n, 1), round(e, 1)); self.latest['gps_alt'] = msg.alt / 1000.0
        elif typ == 'SCALED_PRESSURE':
            self.baro.append((t, baro_alt(msg.press_abs)))
        elif typ == 'EKF_STATUS_REPORT':
            self.latest['ekf'] = (round(msg.velocity_variance, 2), round(msg.pos_horiz_variance, 2),
                                  round(msg.pos_vert_variance, 2), msg.flags)
        elif typ == 'MISSION_CURRENT':
            self.mission_seq = msg.seq; self.mission_total = getattr(msg, 'total', None)
        elif typ == 'GLOBAL_POSITION_INT':
            self.latest['rel_alt'] = msg.relative_alt / 1000.0
            if self.lat0 is not None:
                n, e = self.ne(msg.lat / 1e7, msg.lon / 1e7); self.latest['est_ne'] = (round(n, 1), round(e, 1))
        elif typ == 'NAV_CONTROLLER_OUTPUT':
            self.latest['xtrack'] = round(msg.xtrack_error, 1); self.latest['wp_dist'] = msg.wp_dist
        elif typ == 'STATUSTEXT':
            print(f'[FC] {msg.text}', flush=True)
        for dq in (self.gps, self.baro, self.ins):
            while dq and dq[0][0] < t - 3 * WIN:
                dq.popleft()

    def checks(self):
        now = time.monotonic(); t0 = now - WIN; out = {}
        g0, g1 = self._at(self.gps, t0), (self.gps[-1] if self.gps else None)
        i0, i1 = self._at(self.ins, t0), (self.ins[-1] if self.ins else None)
        if g0 and g1 and g1[0] - g0[0] > WIN * 0.7:
            # step check: position change vs integral of reported velocity
            pts = [s for s in self.gps if s[0] >= g0[0]]
            ivn = sum((b[0] - a[0]) * (a[3] + b[3]) / 2 for a, b in zip(pts, pts[1:]))
            ive = sum((b[0] - a[0]) * (a[4] + b[4]) / 2 for a, b in zip(pts, pts[1:]))
            out['step_m'] = round(math.hypot(g1[1] - g0[1] - ivn, g1[2] - g0[2] - ive), 1)
            if i0 and i1:
                # coherent check: GPS velocity change vs inertial velocity change
                out['gps_vs_imu_dv'] = round(math.hypot((g1[3] - g0[3]) - (i1[1] - i0[1]),
                                                        (g1[4] - g0[4]) - (i1[2] - i0[2])), 2)
        b0, b1 = self._at(self.baro, t0), (self.baro[-1] if self.baro else None)
        if b0 and b1 and i0 and i1:
            # height change: baro vs inertial (down positive in ins)
            out['baro_vs_imu_dh'] = round((b1[1] - b0[1]) - (-(i1[4] - i0[4]) + i0[3] * (i1[0] - i0[0])), 1)
            if g0 and g1:
                out['baro_vs_gps_dh'] = round((b1[1] - b0[1]) - (g1[5] - g0[5]), 1)
        return out

    def tick(self):
        c = self.checks(); L = self.latest
        flags = []
        if (c.get('step_m') or 0) > 6: flags.append('GPS_STEP')
        if (c.get('gps_vs_imu_dv') or 0) > 1.2: flags.append('GPS_WALK')
        if abs(c.get('baro_vs_imu_dh') or 0) > 4: flags.append('BARO')
        if (L.get('tilt') or 0) > 30: flags.append('TILT')
        ekf = L.get('ekf')
        if ekf and (ekf[0] > 0.8 or ekf[1] > 0.8): flags.append('EKF_VAR')
        for f in flags:
            if f not in self.alarm:
                print(f'ALARM {f} {c}', flush=True)
        for f in list(self.alarm):
            if f not in flags:
                print(f'clear {f}', flush=True)
        self.alarm = {f: 1 for f in flags}
        print(f"{time.strftime('%H:%M:%S')} {self.mode} arm={self.armed} wp={self.mission_seq} "
              f"alt={L.get('rel_alt')} tilt={L.get('tilt', 0):.1f} xtrk={L.get('xtrack')} "
              f"wpd={L.get('wp_dist')} ekf={ekf} {c} {' '.join(flags)}", flush=True)
        if self.log:
            self.log.write(json.dumps({'t': time.time(), 'mode': self.mode, 'armed': self.armed,
                                       'seq': self.mission_seq, 'checks': c, 'flags': flags,
                                       **{k: v for k, v in L.items()}}, default=str) + '\n')
            self.log.flush()
        # Response: keep the route flying. Only fight a mode change while airborne & armed.
        if (self.enforce and self.armed and self.mode in ('BRAKE', 'LOITER', 'POSHOLD', 'GUIDED')
                and time.monotonic() - self.last_auto_req > 3):
            print(f'-> requesting AUTO (was {self.mode})', flush=True)
            self.actor.resume_auto(); self.last_auto_req = time.monotonic()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--log')
    p.add_argument('--no-enforce', action='store_true')
    a = p.parse_args()
    m, _ = defense.connect(a.connection, 243)
    req(m, STREAMS)
    g = Guard(m, not a.no_enforce, open(a.log, 'a') if a.log else None)
    print(f'guard connected to {m.target_system}/{m.target_component}; enforce AUTO={g.enforce}', flush=True)
    nxt = time.monotonic() + 1; asked = time.monotonic()
    while True:
        msg = m.recv_match(blocking=True, timeout=0.2)
        if msg and (msg.get_srcSystem(), msg.get_srcComponent()) == (m.target_system, m.target_component):
            g.handle(msg)
        if time.monotonic() >= nxt:
            nxt += 1; g.tick()
        if time.monotonic() - asked > 15:
            req(m, STREAMS); asked = time.monotonic()


if __name__ == '__main__':
    main()
