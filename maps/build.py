"""Build the SolarLab maps from configs/maps.yaml.

Sand and agriculture are USD layers over a sealed v0.8.8 park scene (site.usdc is never modified),
surrounded by the desert or farmland asset. Europe is the converted Solar Farm HD scan (maps/farm.py).
SolarLab-Maps.usda holds all maps in one `map` variant set. Surroundings and ground tint differ from
the v0.8.8 parks: do not pool camera results from these maps with results from the v0.8.8 parks.
"""
import sys, math, json, yaml, numpy as np
from pathlib import Path
from pxr import Usd, UsdGeom as U, UsdShade as S, Gf, Sdf, Vt
from v88.site import Site
from . import farm


def size(usdz):
    """World-space extent of an asset in metres (assets are Y-up, centimetres)."""
    s = Usd.Stage.Open(str(usdz))
    r = U.BBoxCache(Usd.TimeCode.Default(), ['default', 'render']).ComputeWorldBound(s.GetPseudoRoot()).ComputeAlignedRange()
    return np.array(r.GetMax() - r.GetMin()) * U.GetStageMetersPerUnit(s)


def place(s, path, usdz, scale, yaw=0., pos=(0, 0, 0)):
    """Reference a Y-up centimetre asset as Z-up metres: scale (asset axes, metres), then X+90, yaw, move."""
    x = U.Xform.Define(s, path)
    x.AddTranslateOp().Set(Gf.Vec3d(*map(float, pos)))
    x.AddRotateZOp().Set(float(yaw))
    x.AddRotateXOp().Set(90.)
    x.AddScaleOp().Set(Gf.Vec3f(*(float(v) * .01 for v in scale)))
    x.GetPrim().GetReferences().AddReference(str(Path(usdz).resolve()))
    return x.GetPrim()


def drape(s, site, land, bounds):
    """Scale a terrain mesh around the park, level it, sink it under the park and blend it back over band_m."""
    x0, y0, x1, y1 = bounds
    ext = size(land['usdz'])
    k = land['size_m'] / max(ext[0], ext[2])
    c = ((x0 + x1) / 2 + land['offset_m'][0], (y0 + y1) / 2 + land['offset_m'][1], 0)
    prim = place(s, '/World/Land', land['usdz'], (k, k, k), pos=c)
    cache = U.XformCache()
    meshes = [(m, np.array(cache.GetLocalToWorldTransform(m))) for m in Usd.PrimRange(prim) if m.IsA(U.Mesh)]
    world = []
    for m, M in meshes:
        P = np.array(U.Mesh(m).GetPointsAttr().Get(), float)
        world.append(np.c_[P, np.ones(len(P))] @ M)
    A = np.concatenate(world)
    G = np.c_[A[:, :2], np.ones(len(A))]
    slope = np.linalg.lstsq(G, A[:, 2], rcond=None)[0]  # survey meshes carry the hillside; parks are level
    z = A[:, 2] - G @ slope
    rel = land['relief_m'] / np.ptp(z) if 'relief_m' in land else 1.
    dist = lambda x, y: np.hypot(np.maximum(np.maximum(x0 - x, x - x1), 0), np.maximum(np.maximum(y0 - y, y - y1), 0))
    d, band = dist(A[:, 0], A[:, 1]), land['band_m']
    base = np.percentile(z[(d > 0) & (d < band + 5)], 20)  # ground level next to the park
    for (m, M), W in zip(meshes, world):
        x, y = W[:, 0], W[:, 1]
        t = np.clip(dist(x, y) / band, 0, 1)
        w = t * t * (3 - 2 * t)
        z = W[:, 2] - np.c_[x, y, np.ones(len(x))] @ slope
        W[:, 2] = site.height(x, y) + w * ((z - base) * rel + .02) - (1 - w) * .05
        pts = Vt.Vec3fArray.FromNumpy((W @ np.linalg.inv(M))[:, :3].astype('f'))
        U.Mesh(m).GetPointsAttr().Set(pts)
        U.Mesh(m).GetExtentAttr().Set(U.Mesh.ComputeExtent(pts))
        # Cut the park out: long triangles would otherwise bridge over its rolling ground.
        n, f = np.array(U.Mesh(m).GetFaceVertexCountsAttr().Get()), np.array(U.Mesh(m).GetFaceVertexIndicesAttr().Get())
        keep = np.maximum.reduceat(t[f], np.r_[0, np.cumsum(n)[:-1]]) > 0
        U.Mesh(m).GetFaceVertexCountsAttr().Set(Vt.IntArray.FromNumpy(n[keep].astype('i4')))
        U.Mesh(m).GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(f[np.repeat(keep, n)].astype('i4')))
    return len(meshes)


def tile(s, site, land, bounds):
    """Lay a flat textured slab asset as a grid just below the park ground."""
    x0, y0, x1, y1 = bounds
    ext = size(land['usdz'])
    k = land['tile_m'] / max(ext[0], ext[2])
    pi = U.PointInstancer.Define(s, '/World/Land')
    proto = place(s, '/World/Land/Tile', land['usdz'], (k, k * land['furrows'], k))
    r = U.BBoxCache(Usd.TimeCode.Default(), ['default', 'render']).ComputeWorldBound(proto).ComputeAlignedRange()
    lo, hi = np.array(r.GetMin()), np.array(r.GetMax())
    n = math.ceil(land['size_m'] / land['tile_m'])
    g = (np.arange(n) - (n - 1) / 2) * land['tile_m']
    gx, gy = np.meshgrid(g + (x0 + x1) / 2, g + (y0 + y1) / 2)
    xs, ys = np.meshgrid(np.linspace(x0, x1, 40), np.linspace(y0, y1, 40))
    top = site.height(xs, ys).min() - .03  # shortcut: flat slab, fine for flat presets; drape for rolling ground
    pos = np.stack([gx.ravel() - (lo[0] + hi[0]) / 2, gy.ravel() - (lo[1] + hi[1]) / 2, np.full(gx.size, top - hi[2])], 1)
    pi.CreatePrototypesRel().SetTargets([proto.GetPath()])
    pi.CreateProtoIndicesAttr([0] * len(pos))
    pi.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(pos.astype('f')))
    return len(pos)


def build(cfg, out):
    out.mkdir(parents=True)  # fresh output, never overwrite an earlier build
    sites = {}
    for name, m in cfg['maps'].items():
        if m['land']['mode'] == 'convert':
            # Reuse verified RC2 (4K grass PBR) or RC1 Europe conversion if present to avoid re-scanning 10,824 modules
            rc2_eu = Path('data/maps/rc2') / name
            rc1_eu = Path('data/maps/rc1') / name
            if (rc2_eu / 'map.usdc').exists() and (rc2_eu / 'farm.json').exists():
                import shutil
                shutil.copytree(rc2_eu, out / name)
                sites[name] = str((out / name).resolve())
                print('MAP', name, m['title'], 'reuse-rc2-4k-grass', flush=True)
                continue
            elif (rc1_eu / 'map.usdc').exists() and (rc1_eu / 'farm.json').exists():
                import shutil
                shutil.copytree(rc1_eu, out / name)
                sites[name] = str((out / name).resolve())
                print('MAP', name, m['title'], 'reuse-rc1', flush=True)
            else:
                sites[name] = str(farm.build(name, m, out / name).resolve())
            if (Path('data/maps/assets/agri_v2/textures/grass_ground/textures/grass_ground_diff_4k.jpg')).is_file():
                from . import upgrade_europe_grass
                upgrade_europe_grass.upgrade(out / name)
            continue
        if m['land']['mode'] == 'native_v2':
            site = Site(m['site'])
            path = out / name / 'map.usdc'
            path.parent.mkdir()
            s = Usd.Stage.CreateNew(str(path))
            s.GetRootLayer().subLayerPaths.append(str((site.root / 'site.usdc').resolve()))
            s.GetRootLayer().defaultPrim = 'World'
            U.SetStageMetersPerUnit(s, 1); U.SetStageUpAxis(s, U.Tokens.z)
            s.GetPrimAtPath('/World').SetCustomDataByKey('solarlab:title', m['title'])
            s.GetRootLayer().Save()
            sites[name] = str(site.root.resolve())
            print('MAP', name, m['title'], 'native_v2', len([p for p in site.catalogue if p['kind'] == 'panel']), flush=True)
            continue
        site = Site(m['site'])
        path = out / name / 'map.usdc'
        path.parent.mkdir()
        s = Usd.Stage.CreateNew(str(path))
        s.GetRootLayer().subLayerPaths.append(str((site.root / 'site.usdc').resolve()))
        s.GetRootLayer().defaultPrim = 'World'
        U.SetStageMetersPerUnit(s, 1); U.SetStageUpAxis(s, U.Tokens.z)
        s.GetPrimAtPath('/World').SetCustomDataByKey('solarlab:title', m['title'])
        bounds = json.loads((site.root / 'atlas/bounds.json').read_text())
        land = m['land']
        S.Shader.Get(s, '/World/GroundPBR/color').CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*m['ground_tint'], 1))
        for k in range(4):
            s.OverridePrim(f'/World/Horizon{k}').SetActive(False)
        parts = (drape if land['mode'] == 'drape' else tile)(s, site, land, bounds)
        # Apply static PhysX contact colliders for Sand
        from .prepare import solids
        solids(s, site)
        s.GetRootLayer().Save()
        sites[name] = str(site.root.resolve())
        print('MAP', name, m['title'], land['mode'], parts, flush=True)
    root = Usd.Stage.CreateNew(str(out / 'SolarLab-Maps.usda'))
    U.SetStageMetersPerUnit(root, 1); U.SetStageUpAxis(root, U.Tokens.z)
    world = root.DefinePrim('/World', 'Xform'); root.SetDefaultPrim(world)
    vs = world.GetVariantSets().AddVariantSet('map')
    for name in cfg['maps']:
        vs.AddVariant(name); vs.SetVariantSelection(name)
        with vs.GetVariantEditContext():
            # Own path per map: Isaac keeps stale meshes when a switch replaces a prim at the same path.
            root.DefinePrim('/World/' + name, 'Xform').GetReferences().AddReference(str((out / name / 'map.usdc').resolve()))
    vs.SetVariantSelection(cfg['map'])
    world.SetCustomDataByKey('solarlab:sites', sites)
    root.GetRootLayer().Save()
    for name in cfg['maps']:  # self-check: every variant composes the ground and the land, without the removed 72-cell asset
        vs.SetVariantSelection(name)
        assert root.GetPrimAtPath(f'/World/{name}/Ground') and root.GetPrimAtPath(f'/World/{name}/Land'), name
        assert not [l.identifier for l in root.GetUsedLayers() if 'panel_72cell' in l.identifier], name
    vs.SetVariantSelection(cfg['map'])
    print('MAPS', out / 'SolarLab-Maps.usda', flush=True)


if __name__ == '__main__':
    cfg = yaml.safe_load(open(sys.argv[1] if len(sys.argv) > 1 else 'configs/maps.yaml'))
    build(cfg, Path(cfg['out']))
