"""Discover the autopilot, not the first heartbeat from any bus component."""
import time
from pymavlink import mavutil


def connect(endpoint, system_id):
    m = mavutil.mavlink_connection(endpoint, source_system=system_id, autoreconnect=True)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        hb = m.recv_match(type='HEARTBEAT', blocking=True, timeout=1)
        if hb and hb.autopilot != mavutil.mavlink.MAV_AUTOPILOT_INVALID and hb.type != mavutil.mavlink.MAV_TYPE_GCS:
            m.target_system = hb.get_srcSystem()
            m.target_component = hb.get_srcComponent()
            return m, hb
    raise RuntimeError('No autopilot heartbeat on the assigned MAVLink link')
