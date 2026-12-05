#!/usr/bin/env python3
"""Apply a coherent horizontal GPS walk-off and barometric bias together.

The documented Spoofer.load() accepts pressure_hpa alongside mode=walk even
though the basic attack.py CLI exposes those controls separately.
"""
import json
import time
import urllib.request
from pathlib import Path

# Edit these values before copying the profile into the live Red station.
NORTH_M = 30.0
EAST_M = 15.0
RATE_MS = 1.0
PRESSURE_HPA = -1.0
DURATION_S = 1000.0
CONTROL = Path('/workspace/attack.json')
STATUS_URL = 'http://sensor-ingress:8091/status'
WAIT_TIMEOUT_S = 180.0


def write_control(path, intent):
    pending = path.with_suffix('.next')
    pending.write_text(json.dumps(intent) + '\n')
    pending.replace(path)
    print('attack:', intent, flush=True)


def wait_for_open(url, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if json.load(response).get('window', {}).get('open'):
                    print('attack window is OPEN', flush=True)
                    return
        except OSError as error:
            print(f'waiting for arbiter status: {error}', flush=True)
        time.sleep(1)
    raise TimeoutError(f'attack window did not open within {timeout:g} seconds')


def main():
    if RATE_MS <= 0 or DURATION_S <= 0 or WAIT_TIMEOUT_S <= 0:
        raise ValueError('RATE_MS, DURATION_S, and WAIT_TIMEOUT_S must be positive')
    wait_for_open(STATUS_URL, WAIT_TIMEOUT_S)
    try:
        write_control(CONTROL, {'mode': 'walk', 'north_m': NORTH_M, 'east_m': EAST_M,
                                'rate_ms': RATE_MS, 'pressure_hpa': PRESSURE_HPA})
        time.sleep(DURATION_S)
    finally:
        write_control(CONTROL, {'mode': 'stop'})


if __name__ == '__main__':
    main()
