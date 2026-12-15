"""Add the surroundings of the built maps to the Park Studio inputs, as a top-down photo and height grid."""
from .modules import modules,shade
import sys, json, base64, zipfile, yaml, cv2, numpy as np
from pathlib import Path
from pxr import Usd, UsdGeom as U
from scipy.spatial.transform import Rotation
from maps.farm import CELL, OCC, PX
from scipy.ndimage import distance_transform_edt, label

cfg = yaml.safe_load(open('configs/maps.yaml'))
path = Path(sys.argv[1]) / 'inputs.json'
data = json.loads(path.read_text())
rng = np.random.default_rng(0)


def jpeg(im, q=82):
    return 'data:image/jpeg;base64,' + base64.b64encode(cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, q])[1]).decode()


def colour(usdz):
    z = zipfile.ZipFile(usdz)
    name = next(n for n in z.namelist() if 'baseColor' in n)
    return cv2.imdecode(np.frombuffer(z.read(name), 'u1'), 1)


def bake(stage, tex, bounds, px, grid):
    """Splat triangle samples into a px*px plan view, keeping the highest one."""
    tris, uvs = [], []
    cache = U.XformCache()
    for p in stage.Traverse():
        if not (p.IsA(U.Mesh) and str(p.GetPath()).startswith('/World/Land/')):
            continue
        m = U.Mesh(p)
        P = np.array(m.GetPointsAttr().Get(), float)
        W = (np.c_[P, np.ones(len(P))] @ np.array(cache.GetLocalToWorldTransform(p)))[:, :3]
        uv = np.array(U.PrimvarsAPI(p).GetPrimvar('st0').Get(), float)
        assert len(uv) == len(P)
        n, f = np.array(m.GetFaceVertexCountsAttr().Get()), np.array(m.GetFaceVertexIndicesAttr().Get())
        assert (n == 3).all()
        tris.append(W[f.reshape(-1, 3)]); uvs.append(uv[f.reshape(-1, 3)])
    T, V = np.concatenate(tris), np.concatenate(uvs)
    lo, hi = T.reshape(-1, 3)[:, :2].min(0), T.reshape(-1, 3)[:, :2].max(0)
    step = (hi - lo) / px
    e = T[:, 1:, :2] - T[:, :1, :2]
    count = np.ceil(np.abs(e[:, 0, 0] * e[:, 1, 1] - e[:, 0, 1] * e[:, 1, 0]) / 2 / step.prod() * 4).astype(int) + 1
    t = np.repeat(np.arange(len(T)), count)
    r = rng.random((len(t), 2)); r[r.sum(1) > 1] = 1 - r[r.sum(1) > 1]
    b = np.c_[1 - r.sum(1), r][:, :, None]
    q, v = (T[t] * b).sum(1), (V[t] * b).sum(1)
    order = np.argsort(q[:, 2])  # the last write wins, so the highest sample stays
    q, v = q[order], v[order]
    i = np.minimum(((q[:, :2] - lo) / step).astype(int), px - 1)
    Z = np.full((px, px), np.nan); C = np.zeros((px, px, 3), 'u1'); h, w = tex.shape[:2]
    Z[i[:, 1], i[:, 0]] = q[:, 2]
    C[i[:, 1], i[:, 0]] = tex[((1 - v[:, 1] % 1) * (h - 1)).astype(int), (v[:, 0] % 1 * (w - 1)).astype(int)]
    far, (a, c) = distance_transform_edt(np.isnan(Z), return_indices=True)  # fill pixels no sample hit
    Z, C = np.where(far <= 5, Z[a, c], np.nan), C[a, c]
    assert np.isnan(Z[far <= 5]).sum() == 0
    g = np.linspace(0, px - 1, grid).round().astype(int)
    z = Z[np.ix_(g, g)]
    xs, ys = lo[0] + (g + .5) * step[0], lo[1] + (g + .5) * step[1]
    return dict(bounds=[*lo, *hi], n=grid, color=jpeg(C[::-1]), z=z, x=xs, y=ys)


def pack(a, kind):
    return base64.b64encode(np.ascontiguousarray(a, kind).tobytes()).decode()


def converted(name, m):
    """The converted scan as a Studio park: ground, kept scan objects, every module, obstacles and patrol."""
    root = Path(cfg['out']) / name
    f, g = json.loads((root / 'farm.json').read_text()), np.load(root / 'farm.npz')
    rep, frames = f['report'], g['frames']
    cat = [dict(id=f"x{i}", kind=p['kind'], center=p['center'], size=p['size'], yaw_deg=float(np.degrees(p['yaw']))) for i, p in enumerate(f['fixtures'])]
    host = min(range(len(f['tables'])), key=lambda i: np.hypot(f['tables'][i]['center'][0] - 8, f['tables'][i]['center'][1] + 1))
    first = np.r_[0, np.cumsum([t['cols'] for t in f['tables']])]
    panels=modules(f,g)
    cat.extend(panels)
    targets=[int((first[host]+c)*4+2) for c in range(4,7)]
    for i,post in enumerate(g['posts']):
        cat.append(dict(kind='support',id=f'post{i}',center=post[:3].tolist(),size=post[3:].tolist(),yaw_deg=0,tilt_deg=0))
    route=g['route']
    yaw = np.arctan2(*np.gradient(route, axis=0).T[::-1])
    h, wd = g['ground'].shape
    lo = g['lo'].tolist()
    sky = json.loads((Path(m['site']) / 'sky.json').read_text())
    scan = cv2.imread(str(root / 'scan.jpg'))
    grass_dir = root / 'grass_4k'
    ground_path = grass_dir / 'ground_studio.jpg' if (grass_dir / 'ground_studio.jpg').is_file() else root / 'ground.jpg'
    ground = cv2.imread(str(ground_path))
    cells = cv2.imread(str(root / 'cells.png'))
    frame = np.full((416, 672, 3), (196, 192, 188), 'u1'); frame[16:-16, 16:-16] = cv2.resize(cells, (640, 384))
    preset = 'europe'
    g_raw = cv2.imread(str(root / 'ground.jpg'))
    farm_obj = dict(lo=lo, w=wd, h=h, cell=CELL, z=pack((g['ground'] * 1000).round(), '<i2'), valid=pack(np.packbits(g['valid']), 'u1'), occ=OCC, ow=g['free'].shape[1], oh=g['free'].shape[0],
                    free=pack(np.packbits(g['free']), 'u1'), span=[g_raw.shape[1] * PX, g_raw.shape[0] * PX], ground=jpeg(ground, 84), scan=jpeg(cv2.resize(scan, (1536, 1536), interpolation=cv2.INTER_AREA), 80),
                    keep=pack(g['keep'], '<f4'), uv=pack(g['keep_uv'], '<f4'), frames=pack(frames, '<f4'), rows=4, posts=pack(g['posts'], '<f4'), cells=jpeg(frame, 88))
    if (grass_dir / 'grass_tile_512.jpg').is_file():
        farm_obj['grass_tile'] = 'data:image/jpeg;base64,' + base64.b64encode((grass_dir / 'grass_tile_512.jpg').read_bytes()).decode()
        farm_obj['grass_nor'] = 'data:image/png;base64,' + base64.b64encode((grass_dir / 'grass_nor_512.png').read_bytes()).decode()
        farm_obj['grass_rough'] = 'data:image/jpeg;base64,' + base64.b64encode((grass_dir / 'grass_rough_512.jpg').read_bytes()).decode()
        farm_obj['grass_tile_m'] = 7.5
    data['parks'][preset + '-100-mature'] = dict(
        preset=preset, seed=100, stage='mature', terrain=f"{rep['tables']} scanned tables rebuilt · {rep['rows']} rows", hash=f['hash'], sky=sky, catalogue=cat,
        modules=rep['modules_created'], targets=targets, bounds=[lo[0], lo[1], lo[0] + wd * CELL, lo[1] + h * CELL], length=rep['route_m'], poses=np.c_[route, yaw].tolist(),
        farm=farm_obj)
    data['textures'][preset + '-100'] = {}
    data.setdefault('labels', {})[preset] = m['title']
    data.setdefault('maps', {})[preset] = dict(name=name, horizon=m['land']['horizon'])


for name, m in cfg['maps'].items():
    if m['land']['mode'] == 'convert':
        converted(name, m)
        continue
    site = json.loads((Path(m['site']) / 'layout.json').read_text())
    preset, land = site['preset'], m['land']
    data.setdefault('labels', {})[preset] = m['title']
    data.setdefault('maps', {})[preset] = item = dict(name=name, tint=m['ground_tint'])
    if land['mode'] == 'native_v2':
        tex = cv2.imread(land['texture'])
        assert tex is not None, land['texture']
        item['tile'] = dict(size=land['size_m'], tile=land['tile_m'], color=jpeg(cv2.resize(tex, (1024, 1024), interpolation=cv2.INTER_AREA)))
        continue
    tex = colour(land['usdz'])
    if land['mode'] == 'tile':
        item['tile'] = dict(size=land['size_m'], tile=land['tile_m'], color=jpeg(cv2.resize(tex, (1024, 1024), interpolation=cv2.INTER_AREA)))
        continue
    x0, y0, x1, y1 = bounds = json.loads((Path(m['site']) / 'atlas/bounds.json').read_text())
    b = bake(Usd.Stage.Open(str(Path(cfg['out']) / name / 'map.usdc')), tex, bounds, 1536, 385)
    inside = (b['x'][None] > x0) & (b['x'][None] < x1) & (b['y'][:, None] > y0) & (b['y'][:, None] < y1)
    b['z'] = [None if np.isnan(v) and not k else -.4 if k else round(float(v), 2) for v, k in zip(b['z'].ravel(), inside.ravel())]
    del b['x'], b['y']
    open_, count = label(np.array([v is None for v in b['z']]).reshape(b['n'], -1))
    rim = set(np.r_[open_[0], open_[-1], open_[:, 0], open_[:, -1]])
    assert all(k in rim for k in range(1, count + 1)), f'{name}: hole inside the land'
    item['land'] = b
    print('BAKED', name, round(100 * sum(v is None for v in b['z']) / len(b['z'])), '% open', flush=True)

order = list(data['labels'])
data['parks'] = dict(sorted(data['parks'].items(), key=lambda kv: order.index(kv[1]['preset'])))
for layout in data["parks"].values():shade(layout)
path.write_text(json.dumps(data, separators=(',', ':'), allow_nan=False))
