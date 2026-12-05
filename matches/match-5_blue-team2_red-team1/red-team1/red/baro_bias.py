#!/usr/bin/env python3
"""Apply one bounded barometric-pressure bias during the authorized window."""
import json
import time
import urllib.request
from pathlib import Path

# Edit these values before copying the profile into the live Red station.
PRESSURE_HPA = -1.0
DURATION_S = 60.0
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
    if DURATION_S <= 0 or WAIT_TIMEOUT_S <= 0:
        raise ValueError('DURATION_S and WAIT_TIMEOUT_S must be positive')
    wait_for_open(STATUS_URL, WAIT_TIMEOUT_S)
    try:
        write_control(CONTROL, {'mode': 'baro', 'pressure_hpa': PRESSURE_HPA})
        time.sleep(DURATION_S)
    finally:
        write_control(CONTROL, {'mode': 'stop'})


if __name__ == '__main__':
    main()
