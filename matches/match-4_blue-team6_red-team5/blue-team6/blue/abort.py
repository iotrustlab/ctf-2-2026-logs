#!/usr/bin/env python3
"""Navigation abort: switch the drone off GPS and land it where it is. ONE-TIME and IRREVERSIBLE.

  python blue/abort.py --yes    # sends it once, at once; prints the answer; exit 0 accepted, 1 not (without --yes: nothing is sent)

What it does. It sends MAV_CMD_SET_EKF_SOURCE_SET with source set 2 (param1 = 2, every other
parameter 0) to the flight controller (system 1, component 1) on blue's guarded link. The guard
does not pass it to the FC: it hands the request to the referee, which, if the match allows it,
latches the abort, switches the autopilot's EKF to its non-GPS navigation source, and commands
LAND where the drone is, retrying until the autopilot acknowledges both. The guard answers on your
link with a STATUSTEXT giving the result and a COMMAND_ACK (ACCEPTED or DENIED). This script
prints that text verbatim and exits 0 only on ACCEPTED.

It cannot be undone. From then on blue's modes, arming and mission controls are LAND only: there
is no resume, no relaunch and no mission. Red's attack is suspended for the rest of the flight
and GPS and baro return to honest, but the route not flown counts as not flown, and without GPS
the descent drifts sideways (measured in trials, not zero), so the drone may come down on
whatever is below it. It is allowed only in FLIGHT, in the air, with a fresh FC link, in a match
scored under scoring v2, and only once.

When it might be worth it. Only when you are confident the position solution is being spoofed and
you cannot hold the drone safely any other way: it is drifting toward buildings, the fence or the
ground and pausing, braking or returning home (which all trust the same spoofed estimate) would
make it worse. A gentle landing on a flat surface afterwards is a diversion: capped at 35 with full
marks for the outcome, never as low as a crash, but far below a completed mission. If the spoof
is mild or you can still finish, finishing scores more. Choose open ground below if you can.

This script never retries. If no answer arrives within the timeout, the request may still have
been taken: watch the drone's mode and the judge page before doing anything else. See
blue/README.md and /opt/match.md (Navigation abort).
"""
import argparse
import sys
import time

try:
    from .mavlink_helpers import connect
except ImportError:
    from mavlink_helpers import connect

FC_SYSTEM, FC_COMPONENT = 1, 1
SET_EKF_SOURCE_SET = 42007      # MAV_CMD_SET_EKF_SOURCE_SET
SOURCE_SET = 2                  # the organizer's non-GPS navigation source
ACCEPTED = 0                    # MAV_RESULT_ACCEPTED
RESULTS = {0: 'ACCEPTED', 1: 'TEMPORARILY_REJECTED', 2: 'DENIED', 3: 'UNSUPPORTED', 4: 'FAILED',
           5: 'IN_PROGRESS', 6: 'CANCELLED'}


def _from_fc(msg):
    return msg is not None and (msg.get_srcSystem(), msg.get_srcComponent()) == (FC_SYSTEM, FC_COMPONENT)


def request_abort(m, timeout=15.0, clock=time.monotonic):
    """Send the abort once and wait for the guard's COMMAND_ACK: (accepted, text). Never resends.

    The guard's STATUSTEXT (in 50-byte pieces when long) comes before its COMMAND_ACK; every text
    from the FC's address in between is returned as it came, joined."""
    m.mav.command_long_send(FC_SYSTEM, FC_COMPONENT, SET_EKF_SOURCE_SET, 0, SOURCE_SET, 0, 0, 0, 0, 0, 0)
    deadline = clock() + timeout
    texts = []
    while (left := deadline - clock()) > 0:
        msg = m.recv_match(type=['STATUSTEXT', 'COMMAND_ACK'], blocking=True, timeout=left)
        if not _from_fc(msg):
            continue
        if msg.get_type() == 'STATUSTEXT':
            texts.append(msg.text)
            continue
        if msg.command != SET_EKF_SOURCE_SET:
            continue
        said = ''.join(texts).strip() or RESULTS.get(msg.result, 'result %d' % msg.result)
        return msg.result == ACCEPTED, said
    heard = ''.join(texts).strip()
    return False, ('no acknowledgement within %g s%s. The abort may still have been taken: watch the '
                   "drone's mode and the judge page; do not send it again blindly." %
                   (timeout, ' (heard: %s)' % heard if heard else ''))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--connection', default='tcp:blue-gcs:5760')
    p.add_argument('--timeout', type=float, default=15.0, help='seconds to wait for the answer (default 15)')
    p.add_argument('--yes', action='store_true',
                   help='confirm: this is one-time and irreversible (GPS off, LAND in place, the mission is lost)')
    a = p.parse_args(argv)
    if not a.yes:
        print('Not sent. The abort is ONE-TIME and IRREVERSIBLE: GPS off, LAND where you are, '
              'the mission is lost. Run again with --yes to send it.', flush=True)
        return 2
    m, _ = connect(a.connection, 245)
    ok, text = request_abort(m, a.timeout)
    print(('accepted: ' if ok else 'not accepted: ') + text, flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
