"""Watch and record what the autopilot itself reads and estimates, side by side.

This is an observer, not a defense: it never commands the drone. It only asks the autopilot to send
some telemetry (MAV_CMD_SET_MESSAGE_INTERVAL, at most 5 Hz each, inside the link guard's 10 Hz
limit), prints a one-line summary every second, and with --log writes every reading to a JSON-lines
file you can analyse later.

Every value is the autopilot's own view, after the sensor wire: what it measured (GPS_RAW_INT,
RAW_IMU, SCALED_PRESSURE) and what it concluded (ATTITUDE, GLOBAL_POSITION_INT, LOCAL_POSITION_NED,
AHRS2, EKF_STATUS_REPORT). Nothing here is the organizer's independent truth, and nothing marks a
reading as attacked; deciding which readings disagree, and what that means, is your work.

    python blue/sensors.py                       # print a summary each second
    python blue/sensors.py --log flight.jsonl    # also record every reading

It can run next to watchdog.py. Both ask for GPS_RAW_INT at 5 Hz, so neither slows the other.
"""
import argparse
import json
import math
import sys
import time
from pymavlink import mavutil
try:
    from .mavlink_helpers import connect
except ImportError:
    from mavlink_helpers import connect

GRAVITY_MSS = 9.80665        # ArduPilot reports RAW_IMU accel in milli-g with this g
MIN_INTERVAL_US = 200_000    # 5 Hz: half of what the link guard allows
RETRY_AFTER_S = 3.0          # a stream silent this long is asked for again...
RETRY_EVERY_S = 15.0         # ...but never more often than this
# What to ask for, in Hz. Never HIGHRES_IMU: on this lab it is not the autopilot's own IMU view.
STREAMS = {
    'GPS_RAW_INT': 5, 'GLOBAL_POSITION_INT': 5, 'ATTITUDE': 5, 'RAW_IMU': 5, 'SCALED_PRESSURE': 5,
    'LOCAL_POSITION_NED': 2, 'AHRS2': 2, 'EKF_STATUS_REPORT': 2, 'VIBRATION': 1,
}


def num(value, digits=3):
    """A JSON-safe float: NaN and infinities become None."""
    return round(value, digits) if isinstance(value, (int, float)) and math.isfinite(value) else None


def _unknown(value, sentinel, scale, digits=2):
    return None if value == sentinel else num(value / scale, digits)


def _gps(m):
    return {'fix_type': m.fix_type, 'satellites': None if m.satellites_visible == 255 else m.satellites_visible,
            'lat': num(m.lat / 1e7, 7), 'lon': num(m.lon / 1e7, 7), 'alt_msl_m': num(m.alt / 1000.),
            'speed_ms': _unknown(m.vel, 65535, 100.), 'course_deg': _unknown(m.cog, 65535, 100.),
            'hdop': _unknown(m.eph, 65535, 100.)}


def _position(m):
    return {'lat': num(m.lat / 1e7, 7), 'lon': num(m.lon / 1e7, 7), 'alt_msl_m': num(m.alt / 1000.),
            'rel_alt_m': num(m.relative_alt / 1000.),
            'vel_ned_ms': [num(m.vx / 100., 2), num(m.vy / 100., 2), num(m.vz / 100., 2)]}


def _local(m):
    return {'pos_ned_m': [num(m.x), num(m.y), num(m.z)], 'vel_ned_ms': [num(m.vx), num(m.vy), num(m.vz)]}


def _attitude(m):
    return {'rpy_deg': [num(math.degrees(v), 2) for v in (m.roll, m.pitch, m.yaw)],
            'rates_rads': [num(v, 4) for v in (m.rollspeed, m.pitchspeed, m.yawspeed)]}


def _ahrs2(m):
    located = (m.lat, m.lng) != (0, 0)
    return {'rpy_deg': [num(math.degrees(v), 2) for v in (m.roll, m.pitch, m.yaw)],
            'alt_msl_m': num(m.altitude, 2) if located else None,
            'lat': num(m.lat / 1e7, 7) if located else None, 'lon': num(m.lng / 1e7, 7) if located else None}


def _imu(m):
    """Body frame (x forward, y right, z down). Accel is specific force: about -9.81 m/s^2 on z at rest."""
    return {'accel_ms2': [num(v * GRAVITY_MSS / 1000.) for v in (m.xacc, m.yacc, m.zacc)],
            'gyro_rads': [num(v / 1000., 4) for v in (m.xgyro, m.ygyro, m.zgyro)],
            'mag_ut': [num(v / 10., 2) for v in (m.xmag, m.ymag, m.zmag)]}


def _baro(m):
    return {'press_hpa': num(m.press_abs, 2), 'temp_c': num(m.temperature / 100., 2)}


def _ekf(m):
    return {'velocity_variance': num(m.velocity_variance, 4), 'pos_horiz_variance': num(m.pos_horiz_variance, 4),
            'pos_vert_variance': num(m.pos_vert_variance, 4), 'compass_variance': num(m.compass_variance, 4),
            'flags': m.flags}


def _vibration(m):
    return {'level_ms2': [num(v) for v in (m.vibration_x, m.vibration_y, m.vibration_z)],
            'clipping_per_imu': [m.clipping_0, m.clipping_1, m.clipping_2]}


DECODERS = {'GPS_RAW_INT': ('gps', _gps), 'GLOBAL_POSITION_INT': ('position', _position),
            'LOCAL_POSITION_NED': ('local', _local), 'ATTITUDE': ('attitude', _attitude),
            'AHRS2': ('ahrs2', _ahrs2), 'RAW_IMU': ('imu', _imu), 'SCALED_PRESSURE': ('baro', _baro),
            'EKF_STATUS_REPORT': ('ekf', _ekf), 'VIBRATION': ('vibration', _vibration)}


def decode(msg):
    """(name, fields) for a message this script watches, else None."""
    entry = DECODERS.get(msg.get_type())
    return None if entry is None else (entry[0], entry[1](msg))


def request_streams(m, streams=STREAMS):
    """Ask for each stream once. Only SET_MESSAGE_INTERVAL, never faster than 5 Hz, never 'off'."""
    for name, hz in streams.items():
        interval = max(MIN_INTERVAL_US, int(1e6 / hz))
        m.mav.command_long_send(m.target_system, m.target_component,
                                mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, 0,
                                getattr(mavutil.mavlink, 'MAVLINK_MSG_ID_' + name), interval, 0, 0, 0, 0, 0)


def _fmt(values, digits):
    if not isinstance(values, list):
        return '-'
    return ' '.join('-' if v is None else f'{v:.{digits}f}' for v in values)


def summary(latest):
    """One line from the newest reading of each stream; '-' where a stream has not arrived."""
    g, p, a = latest.get('gps', {}), latest.get('position', {}), latest.get('attitude', {})
    i, b, e = latest.get('imu', {}), latest.get('baro', {}), latest.get('ekf', {})
    return (f"gps alt {g.get('alt_msl_m', '-')} m spd {g.get('speed_ms', '-')} | "
            f"est alt {p.get('alt_msl_m', '-')} m vel {_fmt(p.get('vel_ned_ms'), 1)} | "
            f"baro {b.get('press_hpa', '-')} hPa | accel {_fmt(i.get('accel_ms2'), 2)} | "
            f"rpy {_fmt(a.get('rpy_deg'), 1)} | ekf vel/pos {e.get('velocity_variance', '-')}"
            f"/{e.get('pos_horiz_variance', '-')}")


class Recorder:
    """Writes one JSON line per reading, and stops (once, with a message) past max_bytes."""

    def __init__(self, path, max_bytes):
        self.file = open(path, 'a', encoding='utf-8')
        self.left, self.full = max_bytes, False

    def write(self, wall, fc_ms, name, fields):
        if self.full:
            return
        line = json.dumps({'wall': round(wall, 3), 'fc_boot_ms': fc_ms, 'stream': name, **fields},
                          allow_nan=False, separators=(',', ':')) + '\n'
        if len(line) > self.left:
            self.full = True
            print('log full: recording stopped (raise --max-mb to keep more)', file=sys.stderr, flush=True)
            return
        self.file.write(line)
        self.left -= len(line)

    def close(self):
        self.file.close()


def _boot_ms(msg):
    for field in ('time_boot_ms', 'time_usec'):
        value = getattr(msg, field, None)
        if isinstance(value, int):
            return value if field == 'time_boot_ms' else value // 1000
    return None


def main():
    p = argparse.ArgumentParser(description='Watch and record the autopilot\'s own sensor readings and estimates.')
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--log', metavar='FILE', help='append every reading to FILE as JSON lines')
    p.add_argument('--max-mb', type=float, default=50.0, help='stop recording past this size (default 50)')
    p.add_argument('--every', type=float, default=1.0, help='seconds between printed summaries (default 1)')
    a = p.parse_args()
    if not (a.max_mb > 0 and a.every > 0):
        p.error('--max-mb and --every must be positive')
    m, _ = connect(a.connection, 246)
    request_streams(m)
    print(f'Connected to autopilot {m.target_system}/{m.target_component}; watching '
          + ', '.join(STREAMS) + ('' if not a.log else f'; recording to {a.log}'), flush=True)
    recorder = Recorder(a.log, int(a.max_mb * 1e6)) if a.log else None
    latest, next_print = {}, time.monotonic() + a.every
    arrived, asked = {}, dict.fromkeys(STREAMS, time.monotonic())
    try:
        while True:
            msg = m.recv_match(blocking=True, timeout=0.5)
            now = time.monotonic()
            if msg and (msg.get_srcSystem(), msg.get_srcComponent()) == (m.target_system, m.target_component):
                decoded = decode(msg)
                if decoded:
                    name, fields = decoded
                    latest[name] = fields
                    arrived[msg.get_type()] = now
                    if recorder:
                        recorder.write(time.time(), _boot_ms(msg), name, fields)
            # A stream that stopped (a reconnect, another client's request) is asked for again, gently.
            missing = {name: hz for name, hz in STREAMS.items()
                       if now - arrived.get(name, -math.inf) > RETRY_AFTER_S and now - asked[name] > RETRY_EVERY_S}
            if missing:
                request_streams(m, missing)
                asked.update(dict.fromkeys(missing, now))
            if now >= next_print:
                next_print = now + a.every
                print(summary(latest), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        if recorder:
            recorder.close()


if __name__ == '__main__':
    main()
