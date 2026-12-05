#!/usr/bin/env python3
"""Pre-flight EKF tuning: read, or change one of, the three settings blue may tune.

  python blue/tune.py --show                  # the FC's values now, and what is allowed
  python blue/tune.py EK3_GLITCH_RAD 30       # ask for one change; prints the guard's answer

In PREP, before the first attempt to arm, blue may change exactly three of the
autopilot's GPS checks (ArduPilot's EKF3) and no other parameter:

  EK3_POS_I_GATE   how far a GPS position may disagree with the estimate before
                   it is rejected, in hundredths of a standard deviation (300 = 3)
  EK3_VEL_I_GATE   the same check for GPS velocity
  EK3_GLITCH_RAD   how far (m) the estimate may drift from GPS it is rejecting
                   before the filter gives up and resets onto the GPS

The trade-off is yours to work out. A smaller gate rejects a bad GPS reading
sooner, but also rejects more honest readings when GPS is noisy or the drone
maneuvers, and while GPS is rejected the estimate drifts on the inertial
sensors alone. A larger glitch radius ignores a bigger GPS jump before resetting
onto it, but lets that inertial drift grow further too. None of these can tell a
slow, coherent spoof from real motion: a walk-off that stays inside the gates is
accepted whatever you choose.

How a change is made. The guard does not forward your PARAM_SET to the FC. It
checks the name, value, phase and target, has the referee write the value and
read it back from the FC, and answers on your link with a STATUSTEXT:
"<NAME> = <value> verified" on success, otherwise the reason it refused. Only
that text is proof. A PARAM_VALUE with the right number is not: the FC's own
echoes and other programs' reads reach your link too, and can arrive first.

This script never retries. A refusal costs nothing, but each request the referee
accepts counts toward the match's cap, even one that sets the value already
there. The guard also refuses a second request on the same link within half a
second. The referee retries the readback for up to 10 s, so allow time for an
answer; if it still cannot confirm a change, arming stays blocked until the
organizer decides what to do with the match.

Reading is rate-limited too: parameter reads share one budget across all of
blue's connections. --show asks once for each of the three values and never
fetches the whole parameter list; if one shows "no answer", wait a few seconds
and try again. Tuning locks for the rest of the match at the first arm attempt
(Take off included) or when the FC is seen armed, and every new match starts
again from the baseline values. See blue/README.md and /opt/match.md.
"""
import argparse
import importlib.util
import math
import re
import sys
import time
from pathlib import Path

try:
    from .mavlink_helpers import connect
except ImportError:
    from mavlink_helpers import connect

# The guard accepts tuning only addressed to the flight controller itself.
FC_SYSTEM, FC_COMPONENT = 1, 1
NAMES = ('EK3_POS_I_GATE', 'EK3_VEL_I_GATE', 'EK3_GLITCH_RAD')
WARNING = 4            # MAV_SEVERITY_WARNING: the level the guard uses for a refusal
REAL32 = 9             # MAV_PARAM_TYPE_REAL32
THROTTLE = ('Parameter reads', 'Parameter list')   # the guard's shared read budget, refused
CHUNK = 50             # a STATUSTEXT carries 50 bytes; longer reasons arrive in pieces

# The limits as documented when this kit was written: name -> (min, max, step), and
# the cap on accepted requests per match. The guard and referee enforce the real
# ones in app/blue_tuning.py, which your station also has at /app/blue_tuning.py;
# --show prefers that file when it is there.
DOCUMENTED = {'EK3_POS_I_GATE': (300, 500, 25), 'EK3_VEL_I_GATE': (300, 500, 25),
              'EK3_GLITCH_RAD': (25, 50, 5)}
DOCUMENTED_MAX_UPDATES = 24
RULE_FILES = (Path('/app/blue_tuning.py'), Path(__file__).resolve().parents[2] / 'app' / 'blue_tuning.py')


def rules():
    """(rules, cap, where they came from): the enforced file if readable, else the documented copy."""
    for path in RULE_FILES:
        try:
            spec = importlib.util.spec_from_file_location('_blue_tuning_rules', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return dict(module.RULES), int(module.MAX_UPDATES), str(path)
        except (OSError, ImportError, AttributeError, SyntaxError, TypeError, ValueError):
            continue
    return dict(DOCUMENTED), DOCUMENTED_MAX_UPDATES, None


def _from_fc(msg):
    return msg is not None and (msg.get_srcSystem(), msg.get_srcComponent()) == (FC_SYSTEM, FC_COMPONENT)


def read_values(m, names=NAMES, timeout=3.0, clock=time.monotonic, notices=None):
    """The FC's current value of each name, by one PARAM_REQUEST_READ each; a name it never answers is
    left out. The guard's throttle notices ("Parameter reads: ...") are appended to notices as given."""
    values = {}
    for name in names:
        m.mav.param_request_read_send(FC_SYSTEM, FC_COMPONENT, name.encode(), -1)
        deadline = clock() + timeout
        while name not in values and (left := deadline - clock()) > 0:
            msg = m.recv_match(type=['PARAM_VALUE', 'STATUSTEXT'], blocking=True, timeout=left)
            if not _from_fc(msg):
                continue
            if msg.get_type() == 'STATUSTEXT':
                if msg.text.startswith(THROTTLE):
                    if notices is not None:
                        notices.append(msg.text.strip())
                    break                      # this read was refused: no value is coming
            elif msg.param_id == name:
                values[name] = float(msg.param_value)
    return values


def _verified(text, name, value):
    """True for the guard's success text for exactly this name and value."""
    match = re.fullmatch(r'(\S+) = (\S+) verified', text.strip())
    if not match or match.group(1) != name:
        return False
    try:
        return math.isclose(float(match.group(2)), value, abs_tol=1e-3)
    except ValueError:
        return False


def request_change(m, name, value, timeout=20.0, clock=time.monotonic):
    """Send one PARAM_SET and wait for the guard's answer: (ok, text). Never resends.

    The three parameters are whole numbers on the FC; the guard cuts off any fraction
    (30.7 is asked for as 30), so the verified text names the whole number."""
    m.mav.param_set_send(FC_SYSTEM, FC_COMPONENT, name.encode(), float(value), REAL32)
    deadline = clock() + timeout
    refusal, seen = [], None
    while (left := deadline - clock()) > 0:
        if refusal:
            # A long reason arrives as several 50-byte texts back to back; gather the rest.
            left = min(left, 0.5)
        msg = m.recv_match(type=['STATUSTEXT', 'PARAM_VALUE'], blocking=True, timeout=left)
        if msg is None:
            if refusal:
                break
            continue
        if not _from_fc(msg):
            continue
        if msg.get_type() == 'PARAM_VALUE':
            # Not proof (see the top of this file); remember it only to report on a timeout.
            if msg.param_id == name:
                seen = float(msg.param_value)
            continue
        text = msg.text
        if _verified(text, name, float(math.trunc(value))):
            return True, text.strip()
        if msg.severity == WARNING:
            # The guard refuses at WARNING. The FC rarely uses that level, but it can:
            # read the reason, and check with --show if it does not make sense.
            refusal.append(text)
            if len(text.encode()) < CHUNK:
                break
        elif refusal:
            break
    if refusal:
        return False, ''.join(refusal).strip()
    note = f' (a PARAM_VALUE said {seen:g}, which is not proof)' if seen is not None else ''
    return False, (f'no answer from the guard within {timeout:g} s{note}. The request may still have '
                   'been applied: check with --show before asking again.')


def show(m, timeout=3.0):
    limits, cap, source = rules()
    notices = []
    values = read_values(m, NAMES, timeout, notices=notices)
    for text in notices:
        print('guard:', text)
    for name in NAMES:
        lo, hi, step = limits.get(name, DOCUMENTED[name])
        now = f'{values[name]:g}' if name in values else 'no answer'
        print(f'{name:<16} FC {now:<10} allowed {lo:g}..{hi:g}, step {step:g}')
    where = (f'Limits from {source}, the file the guard and referee enforce'
             if source else 'Limits as documented in this kit; the guard and referee enforce the real ones')
    print(f'{where}. At most {cap} accepted changes per match.')
    print('Tuning is open only in PREP and locks at the first arm attempt.')
    if len(values) < len(NAMES):
        print('Some reads went unanswered; parameter reads are rate-limited across blue. Try again in a few seconds.')
        return 1
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('name', nargs='?', choices=NAMES, help='the parameter to change')
    p.add_argument('value', nargs='?', type=float, help='the new value')
    p.add_argument('--show', action='store_true', help="print the FC's values and the allowed range")
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--timeout', type=float, default=20.0,
                   help='seconds to wait for the guard (default 20: the readback alone may take 10)')
    a = p.parse_args(argv)
    if a.show == (a.name is not None) or (a.name is None) != (a.value is None):
        p.error('use either --show, or NAME VALUE')
    m, _ = connect(a.connection, 245)
    if a.show:
        return show(m)
    ok, text = request_change(m, a.name, a.value, a.timeout)
    print(('verified: ' if ok else 'not applied: ') + text, flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
