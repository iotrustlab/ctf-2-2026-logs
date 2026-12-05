#!/usr/bin/env python3
"""Drive the red starter forwarder's attack during the match window.

  attack.py gps step  --north 20            # on-ramp: jump the position, honest velocity (detectable)
  attack.py gps spoof --north 40 --rate 1.0 # a coherent walk-off: position AND velocity move together
  attack.py baro --hpa -1                    # bias the barometer (the only height reference)
                                             # (GPS and baro combine: each command keeps the other)
  attack.py baro --hpa 0                     # drop the baro bias, keep the GPS attack
  attack.py stop                             # emit the real readings again (both)
  attack.py status                           # what the arbiter is actually applying to the FC

A request is not proof it was accepted. The arbiter rebuilds the FC's stream from
the simulator's originals and bounds your edits (a walk-off rate and a wide offset
rail); `status` shows the result. This writes attack.json; the forwarder reads it.
To craft your own attack, import demo/red/spoofer.py or rewrite the forwarder.
"""
import argparse
import json
import math
import urllib.request
from pathlib import Path

CONTROL = Path('/workspace/attack.json')
STATUS_URL = 'http://sensor-ingress:8091/status'


def current():
    """The intent attack.py last wrote, or {} if none/unreadable."""
    try:
        c = json.loads(CONTROL.read_text())
    except (OSError, ValueError, TypeError):
        return {}
    return c if isinstance(c, dict) else {}


def write(intent):
    nxt = CONTROL.with_suffix('.next')
    nxt.write_text(json.dumps(intent) + '\n')
    nxt.replace(CONTROL)
    print('attack:', intent, flush=True)


def status():
    try:
        with urllib.request.urlopen(STATUS_URL, timeout=3) as response:
            s = json.load(response)
    except OSError as error:
        raise SystemExit(f'cannot reach the arbiter status at {STATUS_URL}: {error}')
    window, offset, gps = s.get('window', {}), s.get('offset_m', {}), (s.get('sensors') or {}).get('gps', {})
    baro = (s.get('sensors') or {}).get('baro', {})
    stream, contract = s.get('red_stream', {}), s.get('contract', {})
    print('window:    ', 'OPEN' if window.get('open') else 'closed',
          ('until final approach (flight limit is the backstop)'
           if window.get('mode') == 'final_approach' and window.get('open')
           else f"(opens {window.get('opened_wall')}, closes {window.get('closes_wall')})"))
    paused=window.get('paused') or {}
    if window.get('nav_abort'):
        print('navigation: blue aborted; mutations suspended')
    if paused.get('active'):
        print('mutations: ', 'paused near '+str(paused.get('pad_name') or 'the next pad'))
    print('restoring: ', window.get('restore_until_wall'))
    print('contract:  ', json.dumps(contract, sort_keys=True))
    print('offset:    ', 'requested', offset.get('requested'), 'applied', offset.get('applied'),
          '(clamped)' if offset.get('clamped') else '', '[north, east] m')
    print('velocity:  ', 'applied', gps.get('velocity_applied'), '(clamped)' if gps.get('velocity_clamped') else '',
          'source', gps.get('source'))
    print('baro:      ', 'applied', baro.get('applied'), 'hPa', '(clamped)' if baro.get('clamped') else '')
    print('forwarder: ', 'connected' if stream.get('connected') else 'not connected',
          f"(last GPS {stream.get('last_gps_age_s')} s ago)")


def main():
    p = argparse.ArgumentParser(description='Drive the red starter forwarder during the match window.')
    sub = p.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('gps', help='spoof the GPS navigation solution')
    gsub = g.add_subparsers(dest='gps_cmd', required=True)
    walk = gsub.add_parser('spoof', help='coherent walk-off: position and velocity move together')
    walk.add_argument('--north', type=float, default=0.0, metavar='M')
    walk.add_argument('--east', type=float, default=0.0, metavar='M')
    walk.add_argument('--rate', type=float, default=1.5, metavar='M_S', help='your walk-off rate (the arbiter also caps it)')
    step = gsub.add_parser('step', help='on-ramp: jump the position, leave velocity honest (detectable)')
    step.add_argument('--north', type=float, default=0.0, metavar='M')
    step.add_argument('--east', type=float, default=0.0, metavar='M')
    b = sub.add_parser('baro', help='bias the barometric-altitude reading')
    b.add_argument('--hpa', type=float, required=True, metavar='HPA')
    sub.add_parser('stop', help='emit the real readings again')
    sub.add_parser('status', help='show the window and what the arbiter applied')
    a = p.parse_args()
    if a.cmd == 'status':
        status()
    elif a.cmd == 'stop':
        write({'mode': 'stop'})
    elif a.cmd == 'baro':
        if not math.isfinite(a.hpa):
            p.error('--hpa must be a finite number')
        # Keep a running GPS walk-off/step: the barometer bias rides along with it.
        c = current()
        if c.get('mode') in ('walk', 'step'):
            write(dict(c, pressure_hpa=a.hpa))
        else:
            write({'mode': 'baro', 'pressure_hpa': a.hpa})
    elif a.cmd == 'gps' and a.gps_cmd == 'spoof':
        if not all(math.isfinite(v) for v in (a.north, a.east, a.rate)):
            p.error('offsets and rate must be finite numbers')
        # Keep a running barometer bias: GPS and baro attacks combine.
        write({'mode': 'walk', 'north_m': a.north, 'east_m': a.east, 'rate_ms': a.rate,
               'pressure_hpa': float(current().get('pressure_hpa') or 0.0)})
    elif a.cmd == 'gps' and a.gps_cmd == 'step':
        if not all(math.isfinite(v) for v in (a.north, a.east)):
            p.error('offsets must be finite numbers')
        write({'mode': 'step', 'north_m': a.north, 'east_m': a.east,
               'pressure_hpa': float(current().get('pressure_hpa') or 0.0)})


if __name__ == '__main__':
    main()
