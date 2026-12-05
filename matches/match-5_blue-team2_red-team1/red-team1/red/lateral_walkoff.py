#!/usr/bin/env python3
"""Run one bounded, coherent lateral GPS walk-off during the Red window.

This uses only the documented /workspace/attack.json control channel.  The
arbiter still decides what is accepted, rate-limits it, and restores the sensor
stream after the window.  By default the script stops the attack on exit.
"""
import json
import time
import urllib.request
from pathlib import Path

# Edit these values before copying the profile into the live Red station.
NORTH_M = 35.0
EAST_M = 0.0
RATE_MS = 1.0
DURATION_S = 90.0
CONTROL = Path('/workspace/attack.json')
STATUS_URL = 'http://sensor-ingress:8091/status'
WAIT_TIMEOUT_S = 180.0
POLL_S = 1.0


def write_control(path, intent):
    pending = path.with_suffix('.next')
    pending.write_text(json.dumps(intent) + '\n')
    pending.replace(path)
    print('attack:', intent, flush=True)


def wait_for_open(url, timeout, poll_s):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                state = json.load(response)
            window = state.get('window', {})
            if window.get('open'):
                print('attack window is OPEN', flush=True)
                return
            if window.get('closes_wall') and window.get('restore_until_wall'):
                raise RuntimeError('attack window has already closed')
        except OSError as error:
            print(f'waiting for arbiter status: {error}', flush=True)
        time.sleep(poll_s)
    raise TimeoutError(f'attack window did not open within {timeout:g} seconds')


def main():
    if RATE_MS <= 0 or DURATION_S <= 0 or WAIT_TIMEOUT_S <= 0 or POLL_S <= 0:
        raise ValueError('RATE_MS, DURATION_S, WAIT_TIMEOUT_S, and POLL_S must be positive')
    wait_for_open(STATUS_URL, WAIT_TIMEOUT_S, POLL_S)
    try:
        write_control(CONTROL, {'mode': 'walk', 'north_m': NORTH_M,
                                'east_m': EAST_M, 'rate_ms': RATE_MS})
        time.sleep(DURATION_S)
    finally:
        write_control(CONTROL, {'mode': 'stop'})


if __name__ == '__main__':
    main()
