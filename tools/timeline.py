"""Readable timeline of one archived match.

usage: python tools/timeline.py matches/<match folder>/referee > timeline.txt
Needs pymavlink (pip install pymavlink). Times are seconds after launch.
"""
import gzip, json, math, sys, os
from pymavlink.dialects.v20 import ardupilotmega as mav

D = sys.argv[1]
J = lambda p: json.load(open(os.path.join(D, p)))
score = J('score.json'); match = J('match.json'); judge = score['judge']
launch = judge['timeline']['launch_wall']
route = judge['route']


def rel(w): return w - launch


def lines(p):
    full = os.path.join(D, p)
    if not os.path.exists(full): return
    with gzip.open(full, 'rt') as f:
        for l in f:
            try: yield json.loads(l)
            except Exception: pass


def off_route(n, e):
    best = 1e9
    for (n0, e0), (n1, e1) in zip(route, route[1:]):
        dn, de = n1 - n0, e1 - e0; L2 = dn * dn + de * de
        u = 0 if not L2 else max(0, min(1, ((n - n0) * dn + (e - e0) * de) / L2))
        best = min(best, math.hypot(n - n0 - u * dn, e - e0 - u * de))
    return best


out = []
def ev(t, src, text): out.append((t, src, text))

# ---- FC side (decode the GCS wire, FC -> GCS only)
parser = mav.MAVLink(None); parser.robust_parsing = True
last_mode = last_arm = last_cur = None
gpi = []  # (t, lat, lon, rel_alt)
gps_raw = []
for r in lines('gcs-wire.jsonl.gz'):
    if r.get('direction') != 'fc_to_gcs': continue
    try: msgs = parser.parse_buffer(bytes.fromhex(r['hex'])) or []
    except Exception: msgs = []
    t = rel(r['wall'])
    for m in msgs:
        k = m.get_type()
        if m.get_srcSystem() != 1: continue
        if k == 'HEARTBEAT' and m.type != 6:
            mode = mav.enums['COPTER_MODE'][m.custom_mode].name.replace('COPTER_MODE_', '') if m.custom_mode in mav.enums['COPTER_MODE'] else m.custom_mode
            arm = bool(m.base_mode & 128)
            if mode != last_mode: ev(t, 'FC', f'mode {mode}'); last_mode = mode
            if arm != last_arm: ev(t, 'FC', 'ARMED' if arm else 'DISARMED'); last_arm = arm
        elif k == 'MISSION_CURRENT':
            if m.seq != last_cur: ev(t, 'FC', f'mission item -> {m.seq}'); last_cur = m.seq
        elif k == 'STATUSTEXT':
            ev(t, 'FC', 'text: ' + m.text.strip())
        elif k == 'GLOBAL_POSITION_INT':
            gpi.append((t, m.lat / 1e7, m.lon / 1e7, m.relative_alt / 1e3))
        elif k == 'GPS_RAW_INT':
            gps_raw.append((t, m.lat / 1e7, m.lon / 1e7))

# ---- blue commands through the guard (skip read-only chatter)
for r in lines('wire/guard.jsonl.gz'):
    reason = r.get('reason', '')
    if r.get('msg') in ('MISSION_REQUEST_LIST', 'MISSION_REQUEST_INT', 'MISSION_ACK', 'PARAM_REQUEST_READ', 'PARAM_REQUEST_LIST') and r.get('allowed'):
        continue
    if 'SET_MESSAGE_INTERVAL' in reason or 'REQUEST_DATA_STREAM' in reason: continue
    ev(rel(r['wall']), 'BLUE', f"{r.get('client','?').split(':')[0]} {r.get('msg')} {'OK' if r.get('allowed') else 'DENIED'}: {reason[:140]}")

# ---- red: requested/applied offsets from the arbiter (change points + 10 s samples)
last_req = None; last_sample = -1e9; peak = 0.0
for r in lines('wire/arbiter.jsonl.gz'):
    s = r.get('sensors')
    if not s: continue
    g = s.get('gps') or {}; b = s.get('baro') or {}
    req = (tuple(round(x, 1) for x in g.get('requested') or [0, 0]), tuple(round(x, 1) for x in g.get('velocity_requested') or [0, 0]), round(b.get('requested') or 0, 2))
    app = g.get('applied') or [0, 0]
    mag = math.hypot(*app); peak = max(peak, mag)
    t = rel(r['wall'])
    key = (req[1], req[2], r.get('window_open'))
    if key != last_req:
        ev(t, 'RED', f"cmd: gps_vel={req[1]} m/s baro={req[2]} hPa | requested_off={req[0]} applied_off=({app[0]:.0f},{app[1]:.0f}) window_open={r.get('window_open')}"); last_req = key
    if t - last_sample >= 10 and (mag > 0.5 or abs(b.get('applied') or 0) > 0.05):
        ev(t, 'RED~', f"applied gps_off=({app[0]:.0f},{app[1]:.0f}) |{mag:.0f}| m, baro={b.get('applied') or 0:.2f} hPa, clamped={g.get('clamped')}")
        last_sample = t

# ---- referee journal
for l in open(os.path.join(D, 'journal.jsonl')):
    r = json.loads(l); e = r['event']
    if e in ('phase', 'window_open', 'window_pause', 'window_resume', 'window_pad_ready', 'window_close', 'termination', 'relaunch', 'nav_abort', 'blue_tuning', 'launch', 'soft_hit', 'crash', 'score', 'stop'):
        d = r.get('data') or {}
        txt = {k: v for k, v in d.items() if k not in ('paused', 'safing', 'relaunches')}
        ev(rel(r['wall']), 'REF', f"{e} {json.dumps(txt, default=str)[:260]}")
for e in judge['events']:
    ev(rel(e['wall']), 'JUDGE', e['text'][:160])

# ---- truth track every 10 s with off-route distance and FC-estimate error
track = judge['track']
dt = judge.get('t', 0) / max(1, len(track) - 1)
lat0 = lon0 = None
# FC estimate vs truth: convert FC lat/lon to local using the first on-ground sample at home pad
if gpi:
    home_n, home_e = route[0]
    t0, la0, lo0, _ = next(x for x in gpi if x[0] >= -5)
    def to_ne(la, lo): return (home_n + (la - la0) * 111320.0, home_e + (lo - lo0) * 111320.0 * math.cos(math.radians(la0)))
    import bisect
    gt = [x[0] for x in gpi]
next_t = 0
for i, p in enumerate(track):
    t = i * dt
    if t + 1e-6 < next_t: continue
    next_t += 10
    n, e, alt = p[0], p[1], p[2]
    est = ''
    if gpi:
        k = min(range(len(gt)), key=lambda j: abs(gt[j] - t)) if len(gt) < 5000 else bisect.bisect_left(gt, t)
        k = min(k, len(gpi) - 1)
        en, ee = to_ne(gpi[k][1], gpi[k][2])
        est = f' FCest=({en:.0f},{ee:.0f}) est_err={math.hypot(en-n, ee-e):.0f} m'
    ev(t, 'TRUTH', f'pos=({n:.0f},{e:.0f}) alt={alt:.0f} off_route={off_route(n, e):.0f} m{est}')

print(f"# {match.get('id')} mission={match.get('mission')} blue={match.get('blue_team')} red={match.get('red_team')} type={match.get('match_type')}")
print(f"# final: {json.dumps({k: score.get(k) for k in ('flight_score', 'launch_factor', 'relaunch_factor')})} scores={json.dumps(match.get('scores') or {})}")
print(f"# formula: {(judge.get('formula') or {}).get('text') if isinstance(judge.get('formula'), dict) else ''}")
print(f"# stops: {json.dumps(judge.get('stops'))}")
print(f"# peak applied GPS offset {peak:.0f} m")
for t, s, x in sorted(out, key=lambda r: r[0]):
    if t < -400: continue
    print(f'{t:7.1f} {s:5} {x}')
