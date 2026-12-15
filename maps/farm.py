"""Turn the Solar Farm HD scan into a drivable map: every scanned module becomes a framed glass module.

The survey photo is read from above. Panel tables are found by colour and their modules counted from the
white frame lines. Each table's height, tilt and bend come from the scan surface. The scanned tables are
then cut out, the ground below them is filled in, and everything solid gets collision geometry.
"""
import json, math, zipfile, hashlib, base64, cv2, numpy as np
from pathlib import Path
from scipy import ndimage as nd
from scipy.interpolate import griddata
from scipy.spatial.transform import Rotation as Rot
from v8.poses import basepose

PX = .1        # m, survey photo (the scan texture has 0.115 m texels)
CELL = .4      # m, ground grid
OCC = .25      # m, obstacle grid
RADIUS = .55   # m, rover half diagonal plus 0.1 m
FULL = 29.14   # m, the farm's long table. Half tables are 14.55 m.
POST = .08


class Farm:
    """Route and ground of a converted farm, with the same interface as v88.site.Site."""
    def __init__(self, root):
        self.root = Path(root)
        self.layout = json.loads((self.root / 'farm.json').read_text())
        self.preset, self.hash = 'europe', self.layout['hash']
        self.seed = self.layout.get("seed",100)
        g = np.load(self.root / 'farm.npz')
        self.z, self.lo, self.free, self.route = g['ground'], g['lo'], g['free'], g['route']
        step = np.linalg.norm(np.diff(self.route[:, :2], axis=0), axis=1)
        self.s = np.r_[0, np.cumsum(step)]
        self.length = float(self.s[-1])
        self.yaw_at = np.unwrap(np.arctan2(*np.gradient(self.route[:, :2], axis=0).T[::-1]))

    def height(self, x, y):
        i = [(np.asarray(y) - self.lo[1]) / CELL, (np.asarray(x) - self.lo[0]) / CELL]
        return nd.map_coordinates(self.z, [np.atleast_1d(v) for v in i], order=1, mode='nearest').reshape(np.shape(x))

    def normal(self, x, y, h=.3):
        return [-(self.height(x + h, y) - self.height(x - h, y)) / 2 / h, -(self.height(x, y + h) - self.height(x, y - h)) / 2 / h, 1.]

    def pose(self, d, offset=0.):
        x, y = (np.interp(d, self.s, self.route[:, k]) for k in (0, 1))
        a = float(np.interp(d, self.s, self.yaw_at))
        return basepose(float(x - offset * math.sin(a)), float(y + offset * math.cos(a)), a, self)


def load(land):
    """Scan triangles (metres, Z up, map frame before the height offset), texture coordinates and photo."""
    from pxr import Usd, UsdGeom as U
    s = Usd.Stage.Open(land['usdz'])
    cache, T, V = U.XformCache(), [], []
    for p in s.Traverse():
        if p.IsA(U.Mesh):
            m = U.Mesh(p)
            P = np.array(m.GetPointsAttr().Get(), float)
            W = (np.c_[P, np.ones(len(P))] @ np.array(cache.GetLocalToWorldTransform(p)))[:, :3]
            f = np.array(m.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
            T.append(np.c_[W[:, 0], -W[:, 2], W[:, 1]][f])
            V.append(np.array(U.PrimvarsAPI(p).GetPrimvar('st0').Get(), float)[f])
    T, V = np.concatenate(T), np.concatenate(V)
    T *= land['size_m'] / np.ptp(T[:, :, 0])
    T[:, :, :2] += land['offset_m']
    z = zipfile.ZipFile(land['usdz'])
    return T, V, z.read(next(n for n in z.namelist() if 'baseColor' in n))


def survey(T, V, tex):
    """Top-down photo and highest surface at PX."""
    rng = np.random.default_rng(0)
    lo, hi = T.reshape(-1, 3)[:, :2].min(0), T.reshape(-1, 3)[:, :2].max(0)
    shape = np.ceil((hi - lo) / PX).astype(int)[::-1]
    e = T[:, 1:, :2] - T[:, :1, :2]
    n = np.ceil(abs(e[:, 0, 0] * e[:, 1, 1] - e[:, 0, 1] * e[:, 1, 0]) / 2 / PX ** 2 * 12).astype(int) + 1
    t = np.repeat(np.arange(len(T)), n)
    r = rng.random((len(t), 2)); b = r.sum(1) > 1; r[b] = 1 - r[b]
    b = np.c_[1 - r.sum(1), r][:, :, None]
    q, v = (T[t] * b).sum(1), (V[t] * b).sum(1)
    i = np.minimum(((q[:, :2] - lo) / PX).astype(int), shape[::-1] - 1)
    k = i[:, 1] * shape[1] + i[:, 0]
    Z = np.full(shape.prod(), -np.inf); np.maximum.at(Z, k, q[:, 2])
    top = q[:, 2] > Z[k] - .15
    h, w = tex.shape[:2]
    c = tex[((1 - v[top, 1] % 1) * (h - 1)).astype(int), (v[top, 0] % 1 * (w - 1)).astype(int)].astype(float)
    count = np.bincount(k[top], minlength=shape.prod())
    C = np.stack([np.bincount(k[top], c[:, j], shape.prod()) / np.maximum(count, 1) for j in range(3)], 1)
    far, (a, b) = nd.distance_transform_edt(~np.isfinite(Z).reshape(shape), return_indices=True)
    return np.where(far < 4, Z.reshape(shape)[a, b], np.nan), C.reshape(*shape, 3)[a, b].astype('u1'), lo


def tables(Z, C, lo):
    """Panel tables as dicts: centre, row angle, length, depth. Also the roofs that share the colour."""
    f = cv2.GaussianBlur(C, (5, 5), 0).astype(int)
    b, g, r = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    m = ((((b - g > -2) & (b - r > 0)) | ((f.min(2) > 150) & (b - r > -12))) & ~np.isnan(Z)).astype('u1')
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 3), 'u1')), cv2.MORPH_OPEN, np.ones((13, 13), 'u1'))
    n, label, stat, _ = cv2.connectedComponentsWithStats(m)
    found, other = [], []
    for i in range(1, n):
        if stat[i, 4] < 800:
            continue
        (cx, cy), (w, h), a = cv2.minAreaRect(np.argwhere(label == i)[:, ::-1].astype('f4'))
        if w < h:
            w, h, a = h, w, a - 90
        a, L, D = math.radians((a + 90) % 180 - 90), w * PX + PX, h * PX + PX
        c = np.array([cx, cy]) * PX + PX / 2 + lo
        if D < 2.7:
            other.append(dict(center=c.round(1).tolist(), size=[round(L, 1), round(D, 1)]))
            continue
        e = np.array([math.cos(a), math.sin(a)])
        if L < 35:
            found.append(dict(c=c, L=L, D=D, a=a))
            continue
        full, half = FULL, FULL / 2 - .02
        gap = L - full - (full if L > 50 else half)  # two tables touch in the photo: split at the darker seam
        def seam(s):
            p = ((c + e * (s + np.linspace(-.15, .15, 4)[:, None, None]) + np.array([-e[1], e[0]]) * np.linspace(-1.2, 1.2, 25)[:, None] - lo) / PX).astype(int)
            return C[p[..., 1], p[..., 0]].mean()
        parts = [full, full] if L > 50 else min([[full, half], [half, full]], key=lambda p: seam(-L / 2 + p[0] + gap / 2))
        found.append(dict(c=c + e * (-L / 2 + parts[0] / 2), L=parts[0], D=D, a=a))
        found.append(dict(c=c + e * (L / 2 - parts[1] / 2), L=parts[1], D=D, a=a))
    found.sort(key=lambda t: t['c'][1] + .0187 * t['c'][0])
    row = 0
    for i, t in enumerate(found):
        if i and (t['c'][1] + .0187 * t['c'][0]) - (found[i - 1]['c'][1] + .0187 * found[i - 1]['c'][0]) > 3:
            row += 1
        t['row'] = row
    for k in range(row + 1):  # one direction per row, from the table centres (one table alone is good to 0.3 deg)
        c = np.array([t['c'] for t in found if t['row'] == k])
        a = math.atan(np.polyfit(*c.T, 1)[0])
        for t in found:
            if t['row'] == k:
                t['a'] = a
    return found, other


def count_lines(C, lo, t):
    """Modules along and across a table, from the spacing of the white frame lines in the photo."""
    e, u = np.array([math.cos(t['a']), math.sin(t['a'])]), np.array([-math.sin(t['a']), math.cos(t['a'])])
    s, v = np.arange(-t['L'] / 2, t['L'] / 2, .05), np.arange(-t['D'] / 2, t['D'] / 2, .05)
    p = (t['c'] + s[None, :, None] * e + v[:, None, None] * u - lo) / PX - .5
    g = nd.map_coordinates(C.min(2).astype(float), [p[..., 1], p[..., 0]], order=1)
    def best(profile, x, size, n):
        w = profile - nd.gaussian_filter1d(profile, 15)
        score = [abs((w * np.exp(2j * np.pi * x * k / size)).sum()) for k in n]
        return n[int(np.argmax(score))]
    return (best(g.mean(0), s, t['L'], range(8, 30)),
            best(np.abs(g - nd.gaussian_filter1d(g, 8, axis=0)).mean(1) + g.mean(1) * .5, v, t['D'], range(3, 7)))


def measure(C, lo, found):
    """Set each table's size from its white frame lines. The colour mask alone makes tables about 3% too deep."""
    white = C.min(2).astype(float)
    for t in found:
        e, u = np.array([math.cos(t['a']), math.sin(t['a'])]), np.array([-math.sin(t['a']), math.cos(t['a'])])
        def patch(s, v):
            p = (t['c'] + s[None, :, None] * e + v[:, None, None] * u - lo) / PX - .5
            return nd.map_coordinates(white, [p[..., 1], p[..., 0]], order=1)
        s, v = np.arange(-t['L'] / 2 + .2, t['L'] / 2 - .2, .02), np.arange(-1.15, 1.15, .02)
        w = patch(s, np.arange(-1.1, 1.1, .05)).mean(0); w -= nd.gaussian_filter1d(w, 40)
        pitch = np.linspace(1.25, 1.41, 321)
        t['pitch'] = pitch[np.argmax([abs((w * np.exp(2j * np.pi * s / q)).sum()) for q in pitch])]
        w = patch(s, v).mean(1)
        def seam(at):  # centre of the white line between two module rows
            k = np.abs(v - at) < .22; y = np.clip(w[k] - np.percentile(w[k], 40), 0, None)
            return (v[k] * y).sum() / y.sum()
        t['seams'] = seam(-.76), seam(0.), seam(.76)
    pitch = np.median([t['pitch'] for t in found])
    depth = np.median([t['seams'][2] - t['seams'][0] for t in found]) / 2
    for t in found:
        a, _, b = t['seams']
        good = abs((b - a) / 2 - depth) < .03
        t['c'] = t['c'] + np.array([-math.sin(t['a']), math.cos(t['a'])]) * ((a + b) / 2 if good else 0)
        t['mask'] = t['L'], t['D']
        t['L'] = t['cols'] * (t['pitch'] if abs(t['pitch'] - pitch) < .01 else pitch)
        t['D'] = t['rows'] * ((b - a) / 2 if good else depth)


def fit(Z, lo, t):
    """Scan surface of a table: z = k0 + k1 s + k2 v + k3 s^2 + k4 s v."""
    e, u = np.array([math.cos(t['a']), math.sin(t['a'])]), np.array([-math.sin(t['a']), math.cos(t['a'])])
    s, v = np.meshgrid(np.arange(-t['L'] / 2 + .3, t['L'] / 2 - .3, PX), np.arange(-t['D'] / 2 + .3, t['D'] / 2 - .3, PX))
    s, v = s.ravel(), v.ravel()
    p = ((t['c'] + s[:, None] * e + v[:, None] * u - lo) / PX).astype(int)
    z = Z[p[:, 1], p[:, 0]]
    A = np.c_[np.ones(len(s)), s, v, s * s, s * v]
    keep = np.isfinite(z)
    for _ in range(5):
        k = np.linalg.lstsq(A[keep], z[keep], rcond=None)[0]
        r = z - A @ k
        keep = np.abs(np.nan_to_num(r, nan=9)) < max(.05, 2.5 * np.median(np.abs(r[keep])))
    t.update(k=k, rms=float(np.sqrt((r[keep] ** 2).mean())), used=float(keep.mean()), e=e, u=u, tilt=math.degrees(math.atan(k[2])))


def columns(t):
    """Frame of each module column: centre, rotation (x along the row, y up the slope), module size."""
    k, out = t['k'], []
    for i in range(t['cols']):
        s = (i + .5) / t['cols'] * t['L'] - t['L'] / 2
        x = np.r_[t['e'], k[1] + 2 * k[3] * s]; x /= np.linalg.norm(x)
        y = np.r_[t['u'], k[2] + k[4] * s]; long = np.linalg.norm(y)
        n = np.cross(x, y); n /= np.linalg.norm(n); y = np.cross(n, x)
        out.append((np.r_[t['c'] + t['e'] * s, k[0] + k[1] * s + k[3] * s * s], np.stack([x, y, n], 1), t['L'] / t['cols'], t['D'] * long / t['rows']))
    return out


BOX = np.array([[x, y, z] for z in (-.5, .5) for y in (-.5, .5) for x in (-.5, .5)])
BOXF = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])


def fence(found, height, layout):
    """The added compound keeps its 44 fence pieces, gate and inverter cabin. Each side moves to the nearest
    gap between scanned tables, because the original lines cut through rows. The gate stands open."""
    a = float(np.median([t['a'] for t in found]))
    e, u = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    box = [(t['c'] @ e - t['L'] / 2, t['c'] @ e + t['L'] / 2, t['c'] @ u - t['D'] / 2, t['c'] @ u + t['D'] / 2) for t in found]
    side = lambda p: p['center'][:2]
    pieces = [p for p in layout['catalogue'] if p['kind'] == 'fence']
    x = [p['center'][0] for p in pieces]; y = [p['center'][1] for p in pieces]
    west, east, south, north = min(x), max(x), min(y), max(y)
    mid = np.array([(west + east) / 2, (south + north) / 2])
    def gap(want, spans, width):
        """Centre of the free gap nearest to want."""
        spans = sorted(spans); edges, end = [], -1e9
        for lo_, hi_ in spans:
            if lo_ - end > width and end > -1e9:
                edges.append((end, lo_))
            end = max(end, hi_)
        return min(edges, key=lambda g: abs((g[0] + g[1]) / 2 - want))
    ws, hs = (mid @ e - (east - west) / 2, mid @ e + (east - west) / 2), (mid @ u - (north - south) / 2, mid @ u + (north - south) / 2)
    across = [(b[2], b[3]) for b in box if b[1] > ws[0] and b[0] < ws[1]]
    V = [sum(gap(h, across, 1.)) / 2 for h in hs]
    along = [(b[0], b[1]) for b in box if b[3] > V[0] and b[2] < V[1]]
    track = gap(ws[0], along, 2.)
    W = [track[0] + .25, sum(gap(ws[1], along, .15)) / 2]
    out = []
    def line(p, q, n, kind='fence'):
        for i in range(n):
            c, d = p + (q - p) * (i + .5) / n, q - p
            g = float(height(*c))
            out.append(dict(kind=kind, center=[*c, g + .9], size=[float(np.linalg.norm(d)) / n, .05, 1.8], yaw=math.atan2(d[1], d[0])))
    at = lambda s, v: s * e + v * u
    centre = min(max((track[0] + track[1]) / 2, W[0] + 2.0), track[1] - 1.9)
    g0, g1 = centre - 1.85, centre + 1.85
    n_south = sum(abs(p['center'][1] - south) < .1 for p in pieces)
    if g0 - W[0] > .2:
        line(at(W[0], V[0]), at(g0, V[0]), 1); n_south -= 1
    line(at(g1, V[0]), at(W[1], V[0]), n_south)
    line(at(W[1], V[0]), at(W[1], V[1]), sum(abs(p['center'][0] - east) < .1 for p in pieces))
    line(at(W[1], V[1]), at(W[0], V[1]), sum(abs(p['center'][1] - north) < .1 for p in pieces))
    line(at(W[0], V[1]), at(W[0], V[0]), sum(abs(p['center'][0] - west) < .1 for p in pieces))
    line(at(g0, V[0]), at(g0, V[0] - 3.7), 1, 'gate')
    c = at(W[1] - 1.6, V[1] - .75)
    out.append(dict(kind='inverter', center=[*c, float(height(*c)) + 1.1], size=[2., 1.2, 2.2], yaw=a))
    moved = [round(float(v), 2) for v in (W[0] - ws[0], W[1] - ws[1], V[0] - hs[0], V[1] - hs[1])]
    return out, dict(zip(['west', 'east', 'south', 'north'], moved))


def raster(shape, lo, quads, cell):
    m = np.zeros(shape, 'u1')
    for q in quads:
        cv2.fillPoly(m, [np.round((np.asarray(q)[:, :2] - lo) / cell - .5).astype('i4')], 1)
    return m.astype(bool)


def rect(c, e, L, D):
    u = np.array([-e[1], e[0]])
    return [c + e * x * L / 2 + u * y * D / 2 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def plan_route(free, lo, found, start):
    """Patrol every lane between rows once, nearest lane first, joined by shortest clear paths."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    h, w = free.shape
    near = nd.distance_transform_edt(free) * OCC
    idx = np.arange(h * w).reshape(h, w)
    I, J, D = [], [], []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = (slice(0, h - dy), slice(max(0, -dx), w - max(0, dx))); b = (slice(dy, h), slice(max(0, dx), w + min(0, dx)))
        ok = free[a] & free[b]
        I.append(idx[a][ok]); J.append(idx[b][ok])
        D.append(OCC * math.hypot(dx, dy) * (1 + 1.5 * np.exp(-np.minimum(near[a], near[b])[ok] / .5)))
    I, J, D = map(np.concatenate, (I, J, D))
    graph = coo_matrix((np.r_[D, D], (np.r_[I, J], np.r_[J, I])), (h * w, h * w)).tocsr()
    cell = lambda p: tuple(((np.asarray(p) - lo) / OCC).astype(int))
    a = float(np.median([t['a'] for t in found])); e, u = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    rows = [np.mean([t['c'] @ u for t in found if t['row'] == k]) for k in range(found[-1]['row'] + 1)]
    lanes = []
    for v in (np.array(rows[:-1]) + np.array(rows[1:])) / 2:
        spans = [t['c'] @ e + s * t['L'] / 2 for t in found for s in (-1, 1) if abs(t['c'] @ u - v) < 5]
        s = np.arange(min(spans), max(spans), OCC)
        p = s[:, None] * e + v * u
        i = ((p - lo) / OCC).astype(int)
        ok = free[i[:, 1].clip(0, h - 1), i[:, 0].clip(0, w - 1)]
        label, n = nd.label(ok)
        lanes += [(p[label == k][0], p[label == k][-1]) for k in range(1, n + 1) if (label == k).sum() * OCC > 4]
    path, pos, todo = [np.asarray(start, float)], np.asarray(start, float), list(range(len(lanes)))
    missed = []
    while todo:
        cx, cy = cell(pos)
        dist, prev = dijkstra(graph, indices=idx[cy, cx], return_predecessors=True)
        ends = [(dist[idx[cell(lanes[k][s])[::-1]]], k, s) for k in todo for s in (0, 1)]
        d, k, s = min(ends)
        if not np.isfinite(d):
            missed = todo; break
        node, link = idx[cell(lanes[k][s])[::-1]], []
        while node >= 0:
            link.append(lo + (np.array([node % w, node // w]) + .5) * OCC); node = prev[node]
        path += link[::-1][1:-1] + [lanes[k][s], lanes[k][1 - s]]
        pos = lanes[k][1 - s]; todo.remove(k)
    p = np.array(path); p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.arange(0, s[-1], .25)
    p = np.stack([np.interp(t, s, p[:, k]) for k in (0, 1)], 1)
    smooth = nd.gaussian_filter1d(p, 2, axis=0, mode='nearest')
    i = ((smooth - lo) / OCC).astype(int)
    tight = nd.gaussian_filter1d((~nd.binary_erosion(free)[i[:, 1], i[:, 0]]).astype(float), 3)[:, None]
    return np.where(tight > .02, p, smooth), len(lanes), len(missed)  # corners next to an obstacle stay unsmoothed


def analyse(land, layout):
    T, V, jpg = load(land)
    tex = cv2.imdecode(np.frombuffer(jpg, 'u1'), 1)
    Z, C, lo = survey(T, V, tex)
    found, other = tables(Z, C, lo)
    fallback = []
    for t in found:
        cols, rows = count_lines(C, lo, t)
        t['seen'] = (cols, rows)
        want = 22 if t['L'] > 20 else 11
        t['cols'], t['rows'] = want, 4
        if (cols, rows) != (want, 4):
            fallback.append(dict(center=t['c'].round(1).tolist(), lines=[cols, rows], used=[want, 4]))
    measure(C, lo, found)
    for t in found:
        fit(Z, lo, t)
    # Ground: take out tables and objects, then interpolate across the holes.
    shape = np.ceil(np.array(Z.shape) * PX / CELL).astype(int)
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    X, Y = lo[0] + xx * CELL, lo[1] + yy * CELL
    i = np.minimum((yy * CELL / PX).astype(int), Z.shape[0] - 1), np.minimum((xx * CELL / PX).astype(int), Z.shape[1] - 1)
    z = nd.generic_filter(np.nan_to_num(Z, nan=-1e3), np.median, 3)[i]
    valid = z > -500
    cut = raster(shape, lo - CELL / 2, [rect(t['c'], t['e'], t['mask'][0] + 1.6, t['mask'][1] + 1.6) for t in found], CELL)
    def fill(hole):
        ok = valid & ~hole
        edge = ok & nd.binary_dilation(hole, iterations=3)
        g = z.copy()
        g[hole & valid] = griddata(np.c_[X[edge], Y[edge]], z[edge], (X[hole & valid], Y[hole & valid]), 'linear')
        bad = np.isnan(g); near = nd.distance_transform_edt(~edge, return_indices=True)[1]
        g[bad] = z[near[0], near[1]][bad]
        return g
    g = fill(cut)
    low = np.where(valid, g, np.inf)
    low = nd.grey_opening(np.where(valid, g, g[valid].max()), size=(31, 31))
    thing = valid & ~cut & (g - nd.gaussian_filter(low, 2) > .5)
    thing = nd.binary_opening(thing)
    ground = fill(cut | nd.binary_dilation(thing, iterations=2))
    ground = np.where(valid, ground, np.nan)
    i = nd.distance_transform_edt(~valid, return_indices=True)[1]
    ground = ground[i[0], i[1]]
    z0 = float(ground[int((-4 - lo[1]) / CELL), int((-6.25 - lo[0]) / CELL)])
    ground -= z0; T[:, :, 2] -= z0
    for t in found:
        t['k'][0] -= z0
    sample = lambda x, y: nd.map_coordinates(ground, [np.atleast_1d((y - lo[1]) / CELL), np.atleast_1d((x - lo[0]) / CELL)], order=1, mode='nearest')[0]
    fixtures, moved = fence(found, sample, layout)
    # Scan triangles that belong to things standing on the ground (buildings, green container, trees, hedge).
    j = ((T[:, :, :2] - lo) / CELL).round().astype(int)
    j = j[..., 1].clip(0, shape[0] - 1), j[..., 0].clip(0, shape[1] - 1)
    keep = nd.binary_dilation(thing, iterations=1)[j].any(1) & ~cut[j].any(1) & ((T[:, :, 2] - ground[j]).max(1) > .12)
    # Photo without panels: each table is covered with the sunlit grass just south of it.
    photo = C.copy(); yy, xx = np.mgrid[:C.shape[0], :C.shape[1]]
    for t in found:
        r = np.array(rect(t['c'], t['e'], t['L'] + 1, t['D'] + .8))
        a, b = ((r.min(0) - lo) / PX).astype(int), ((r.max(0) - lo) / PX).astype(int) + 1
        a = np.maximum(a, 0)
        q = np.stack([xx[a[1]:b[1], a[0]:b[0]], yy[a[1]:b[1], a[0]:b[0]]], -1) * PX + lo - t['c']
        s, v = q @ t['e'], q @ t['u'] + t['D'] / 2 + .4
        m = (abs(s) < t['L'] / 2 + .5) & (v > 0) & (v < t['D'] + .8)
        down = v + .1 + 1.9 * (1 - abs(1 - (v / 1.9) % 2)) - .0
        p = ((t['c'] + s[..., None] * t['e'] + (v - down - t['D'] / 2 - .4)[..., None] * t['u'] - lo) / PX).astype(int)
        src = C[p[..., 1].clip(0, C.shape[0] - 1), p[..., 0].clip(0, C.shape[1] - 1)]
        photo[a[1]:b[1], a[0]:b[0]][m] = src[m]
    # What the rover may not touch, and where it can go.
    oshape = np.ceil(np.array(Z.shape) * PX / OCC).astype(int)
    solid = raster(oshape, lo, [rect(t['c'], t['e'], t['L'], t['D']) for t in found], OCC)
    solid |= raster(oshape, lo, [rect(np.array(p['center'][:2]), np.array([math.cos(p['yaw']), math.sin(p['yaw'])]), p['size'][0], max(p['size'][1], .3)) for p in fixtures], OCC)
    yy, xx = np.mgrid[:oshape[0], :oshape[1]]
    k = np.minimum((yy * OCC / CELL).round().astype(int), shape[0] - 1), np.minimum((xx * OCC / CELL).round().astype(int), shape[1] - 1)
    gy, gx = np.gradient(nd.gaussian_filter(ground, 1), CELL)
    edge = nd.binary_erosion(valid, iterations=3)
    solid |= thing[k] | ~edge[k] | (np.hypot(gx, gy) > math.tan(math.radians(20)))[k]
    free = nd.distance_transform_edt(~solid) * OCC > RADIUS
    start = np.array([-6.25, -7.]); near = nd.distance_transform_edt(~free, return_indices=True)[1]
    c = ((start - lo) / OCC).astype(int); start = lo + (near[::-1, c[1], c[0]] + .5) * OCC
    label, _ = nd.label(free, np.ones((3, 3))); c = ((start - lo) / OCC).astype(int)
    reach = label == label[c[1], c[0]]
    route, lanes, missed = plan_route(reach, lo, found, start)
    i = ((route - lo) / OCC).astype(int)
    clear = nd.distance_transform_edt(~solid)[i[:, 1], i[:, 0]] * OCC
    assert clear.min() > .45, ('the route clips an obstacle', clear.min(), route[clear <= .45][:20].round(1).tolist())
    return dict(T=T, V=V, jpg=jpg, keep=keep, found=found, other=other, fallback=fallback, ground=ground, valid=valid, photo=photo,
                lo=lo, fixtures=fixtures, moved=moved, free=reach, route=route, lanes=lanes, missed=missed, sample=sample,
                reach=float(reach.sum() / free.sum()), thing=thing)


def build(name, m, out):
    from pxr import Usd, UsdGeom as U, UsdShade as S, UsdPhysics as P, Gf, Sdf, Vt
    land, park = m['land'], Path(m['site'])
    layout = json.loads((park / 'layout.json').read_text())
    d = analyse(land, layout); found, lo = d['found'], d['lo']
    out.mkdir()
    (out / 'scan.jpg').write_bytes(d['jpg'])
    cv2.imwrite(str(out / 'ground.jpg'), d['photo'][::-1], [cv2.IMWRITE_JPEG_QUALITY, 92])
    rng = np.random.default_rng(1)  # one module face: 10 x 6 silicon cells with busbars
    px = 64; face = np.full((6 * px, 10 * px, 3), (205, 200, 196), 'f4')
    for j in range(6):
        for i in range(10):
            c = np.array([92, 42, 17]) * rng.uniform(.9, 1.12)
            face[j * px + 2:(j + 1) * px - 2, i * px + 2:(i + 1) * px - 2] = c
            for b in (.25, .5, .75):
                y = int((j + b) * px); face[y - 1:y + 1, i * px + 2:(i + 1) * px - 2] = (150, 140, 132)
    cv2.imwrite(str(out / 'cells.png'), face.clip(0, 255).astype('u1'))

    s = Usd.Stage.CreateNew(str(out / 'map.usdc'))
    U.SetStageMetersPerUnit(s, 1); U.SetStageUpAxis(s, U.Tokens.z)
    world = U.Xform.Define(s, '/World').GetPrim(); s.SetDefaultPrim(world)
    world.SetCustomDataByKey('solarlab:title', m['title'])
    sky = Sdf.Layer.FindOrOpen(str((park / 'site.usdc').resolve()))
    for k in ('Sun', 'Sky'):
        assert Sdf.CopySpec(sky, '/World/' + k, s.GetRootLayer(), '/World/' + k)
    T = Sdf.ValueTypeNames

    def material(key, colour=None, image=None, rough=.9, metal=0.):
        base = '/World/Looks/' + key
        mat = S.Material.Define(s, base)
        def shader(n, kind):
            a = S.Shader.Define(s, f'{base}/{n}'); a.CreateIdAttr(kind); return a
        f = shader('surface', 'UsdPreviewSurface')
        f.CreateInput('roughness', T.Float).Set(rough); f.CreateInput('metallic', T.Float).Set(metal)
        if image:
            uv = shader('uv', 'UsdPrimvarReader_float2'); uv.CreateInput('varname', T.Token).Set('st')
            t = shader('image', 'UsdUVTexture'); t.CreateInput('file', T.Asset).Set('./' + image)
            t.CreateInput('st', T.Float2).ConnectToSource(uv.ConnectableAPI(), 'result')
            f.CreateInput('diffuseColor', T.Color3f).ConnectToSource(t.ConnectableAPI(), 'rgb')
        else:
            f.CreateInput('diffuseColor', T.Color3f).Set(Gf.Vec3f(*colour))
        mat.CreateSurfaceOutput().ConnectToSource(f.ConnectableAPI(), 'surface')
        return mat

    def mesh(path, pts, tris, mat=None, uv=None, solid=False):
        g = U.Mesh.Define(s, path)
        pts = Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(pts, 'f4'))
        g.CreatePointsAttr(pts); g.CreateExtentAttr(U.Mesh.ComputeExtent(pts)); g.CreateSubdivisionSchemeAttr('none')
        g.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(tris), 3, 'i4')))
        g.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.ascontiguousarray(tris, 'i4').ravel())); g.CreateDoubleSidedAttr(True)
        if uv is not None:
            U.PrimvarsAPI(g).CreatePrimvar('st', T.TexCoord2fArray, 'vertex').Set(Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(uv, 'f4')))
        if mat:
            S.MaterialBindingAPI.Apply(g.GetPrim()).Bind(mat)
        if solid:
            P.CollisionAPI.Apply(g.GetPrim()); P.MeshCollisionAPI.Apply(g.GetPrim()).CreateApproximationAttr('none')
        return g

    alu = material('Aluminium', (.62, .64, .66), rough=.35, metal=.6)
    h, w = d['ground'].shape
    yy, xx = np.mgrid[:h, :w]
    pts = np.stack([lo[0] + xx * CELL, lo[1] + yy * CELL, d['ground']], -1).reshape(-1, 3)
    a = np.arange(h * w).reshape(h, w)[:-1, :-1]
    v = d['valid']; a = a[v[:-1, :-1] & v[1:, :-1] & v[:-1, 1:] & v[1:, 1:]]
    ph, pw = d['photo'].shape[:2]
    mesh('/World/Ground', pts, np.r_[np.c_[a, a + 1, a + w + 1], np.c_[a, a + w + 1, a + w]], material('Ground', image='ground.jpg'),
         np.stack([(xx * CELL) / (pw * PX), (yy * CELL) / (ph * PX)], -1).reshape(-1, 2), solid=True)
    K = d['T'][d['keep']]
    mesh('/World/Land', K.reshape(-1, 3), np.arange(len(K) * 3).reshape(-1, 3), material('Scan', image='scan.jpg'), d['V'][d['keep']].reshape(-1, 2), solid=True)
    mesh('/World/Horizon', [[-900, -900, -9], [900, -900, -9], [900, 900, -9], [-900, 900, -9]], [[0, 1, 2], [0, 2, 3]], material('Horizon', land['horizon']))

    # Panels. One prototype in unit size: a frame around a glass face carrying the cells.
    proto = U.Xform.Define(s, '/World/Panels/Module'); t, b = .035, .022
    frame = [([0, .5 - b / 2, 0], [1, b, 1]), ([0, b / 2 - .5, 0], [1, b, 1]), ([.5 - b / 2, 0, 0], [b, 1, 1]), ([b / 2 - .5, 0, 0], [b, 1, 1]), ([0, 0, -.2], [.99, .99, .1])]
    mesh('/World/Panels/Module/Frame', np.concatenate([BOX * z + c for c, z in frame]), np.concatenate([BOXF + 8 * i for i in range(len(frame))]), alu)
    q = np.array([[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]])
    mesh('/World/Panels/Module/Glass', np.c_[q * (1 - 2 * b), np.full(4, .42)], [[0, 1, 2], [0, 2, 3]], material('Glass', image='cells.png', rough=.12), q + .5)

    pos, rot, size, beams, legs, solids = [], [], [], [], [], []
    frames = []
    for t_ in found:
        col = columns(t_)
        for i, (c, R, mw, mh) in enumerate(col):
            qx = Rot.from_matrix(R).as_quat(); frames.append([*c, *qx, mw, mh])
            for j in range(t_['rows']):
                pos.append(c + R[:, 1] * (j + .5 - t_['rows'] / 2) * mh); rot.append(qx); size.append((mw - .02, mh - .02, t))
            D = mh * t_['rows']
            solids.append((c, R, (mw, D, .05)))
            for f in (-.27, .27):
                beams.append((c + R[:, 1] * f * D - R[:, 2] * .06, R, (mw + .02, .05, .08)))
            if i % 4 == 1 or i == len(col) - 1 or i == 0:
                for f in (-.27, .27):
                    top = c + R[:, 1] * f * D - R[:, 2] * .09; g = float(d['sample'](*top[:2]))
                    if top[2] - g > .05:
                        legs.append((np.r_[top[:2], (top[2] + g - .3) / 2], np.eye(3), (POST, POST, top[2] - g + .3)))
    def instances(path, targets, pos, quat, size):
        pi = U.PointInstancer.Define(s, path)
        pi.CreatePrototypesRel().SetTargets([Sdf.Path(p) for p in targets]); pi.CreateProtoIndicesAttr([0] * len(pos))
        pi.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.array(pos, 'f4'))); pi.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.array(size, 'f4')))
        pi.CreateOrientationsAttr([Gf.Quath(float(q[3]), float(q[0]), float(q[1]), float(q[2])) for q in quat])
        return pi
    instances('/World/Panels', ['/World/Panels/Module'], pos, rot, size)
    fence_bars = []
    for p in d['fixtures']:
        R = Rot.from_euler('z', p['yaw']).as_matrix(); c = np.array(p['center']); L, W, H = p['size']
        solids.append((c, R, (L, W, H)))
        if p['kind'] != 'fence':
            mesh(f"/World/Fixtures/{p['kind']}", (BOX * p['size']) @ R.T + c, BOXF, material(p['kind'], (.1, .26, .2) if p['kind'] == 'gate' else (.9, .83, .66)))
            continue
        fence_bars += [(c + [0, 0, H * (j / 3 - .5)], R, (L, .024, .022)) for j in range(4)] + [(c - R[:, 0] * L / 2, R, (.064, .064, H))]
    for key, group in (('Beams', beams), ('Posts', legs), ('Fence', fence_bars)):
        mesh(f'/World/{key}/Bar', BOX, BOXF, alu)
        instances(f'/World/{key}', [f'/World/{key}/Bar'], [g[0] for g in group], [Rot.from_matrix(g[1]).as_quat() for g in group], [g[2] for g in group])
    solids += legs
    edge = cv2.findContours(nd.binary_erosion(d['valid'], iterations=2).astype('u1'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    for ring in edge:  # invisible kerb, so nothing drives off the scan
        r = cv2.approxPolyDP(ring, 1., True)[:, 0] * CELL + lo
        for p, q in zip(r, np.roll(r, -1, 0)):
            L = np.linalg.norm(q - p); R = Rot.from_euler('z', math.atan2(*(q - p)[::-1])).as_matrix(); c = (p + q) / 2
            solids.append((np.r_[c, float(d['sample'](*c))], R, (L + .1, .2, 6.)))
    col = mesh('/World/Solid', np.concatenate([(BOX * z) @ np.asarray(R).T + c for c, R, z in solids]), np.concatenate([BOXF + 8 * i for i in range(len(solids))]), solid=True)
    col.CreatePurposeAttr('guide')
    s.GetRootLayer().Save()

    seen = sum(t['seen'][0] * t['seen'][1] for t in found)
    rep = dict(tables=len(found), rows=found[-1]['row'] + 1, modules_from_length=sum(t['cols'] * t['rows'] for t in found), modules_from_frame_lines=int(seen),
               modules_created=len(pos), line_count_differs=d['fallback'], roofs_ignored=d['other'],
               tilt_deg=[round(min(t['tilt'] for t in found), 1), round(max(t['tilt'] for t in found), 1)],
               fit_rms_m=[round(float(np.median([t['rms'] for t in found])), 3), round(max(t['rms'] for t in found), 3)],
               scan_module_m=[round(float(np.mean([t['pitch'] for t in found])), 3), round(float(np.mean([(t['seams'][2] - t['seams'][0]) / 2 / math.cos(math.radians(t['tilt'])) for t in found])), 3)],
               built_module_m=[round(float(np.mean([f[7] for f in frames])), 3), round(float(np.mean([f[8] for f in frames])), 3)],
               fence_pieces=sum(p['kind'] == 'fence' for p in d['fixtures']), fence_moved_m=d['moved'], lanes=d['lanes'], lanes_unreached=d['missed'],
               reachable_free_ground=round(d['reach'], 4), route_m=round(float(np.linalg.norm(np.diff(d['route'], axis=0), axis=1).sum()), 1),
               scan_triangles=len(d['T']), scan_triangles_kept=int(d['keep'].sum()))
    meta = dict(report=rep, bounds=[-12., -9., 26., 27.], tables=[dict(row=t['row'], center=t['c'].round(3).tolist(), size=[round(t['L'], 3), round(t['D'], 3)], yaw_deg=round(math.degrees(t['a']), 3), tilt_deg=round(t['tilt'], 2), cols=t['cols'], rows=t['rows']) for t in found], fixtures=d['fixtures'])
    meta['hash'] = hashlib.sha256(json.dumps(meta).encode()).hexdigest()
    (out / 'farm.json').write_text(json.dumps(meta))
    np.savez_compressed(out / 'farm.npz', ground=d['ground'].astype('f4'), valid=d['valid'], lo=lo, free=d['free'], route=d['route'],
                        frames=np.array(frames, 'f4'), keep=K.astype('f4'), keep_uv=d['V'][d['keep']].astype('f4'), posts=np.array([[*g[0], *g[2]] for g in legs], 'f4'))
    assert rep['modules_created'] == rep['modules_from_length'] and not d['missed'], rep
    print('FARM', json.dumps(rep, indent=1), flush=True)
    return out
