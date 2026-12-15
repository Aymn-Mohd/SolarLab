"""Upgrade Europe's /World/Ground in data/maps/rc2/europe/map.usdc with 4K Poly Haven PBR grass_ground_4k
(diffuse + OpenGL normal + roughness) while blending in the scan's gravel/dirt access roads cleanly via
an opaque MaterialX multi-UV surface shader (zero transparent-decal Fresnel gloss, zero tiling seams),
and generate matching Studio textures.

Leaves Europe's terrain height mesh, 10,824 rebuilt modules, posts, buildings, green container, trees,
and all PhysX collision geometry completely untouched.

Usage:
  PYTHONPATH=. .local/v8/bin/python maps/upgrade_europe_grass.py data/maps/rc2/europe
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault('OPENCV_IO_ENABLE_OPENEXR', '1')

import cv2
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom as U, UsdShade as S, Vt

GRASS_SRC = Path('data/maps/assets/agri_v2/textures/grass_ground/textures')
TILE_M = 7.5  # metres per 4K tile -> 1.83 mm/texel up close, zero visible tiling with tonal equalization


def periodic_equalize(img_bgr: np.ndarray, sigma: float = 280.0, strength: float = 0.55) -> np.ndarray:
    """Flatten only low-frequency (>1.5 m) brightness/color patches on a seamless tile using circular FFT blur,
    preserving 100% of blade/clump micro-detail and exact periodic edge continuity."""
    f = img_bgr.astype(np.float32)
    h, w = f.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    gauss = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (fx ** 2 + fy ** 2)).astype(np.float32)
    out = np.empty_like(f)
    for c in range(3):
        ch = f[:, :, c]
        low = np.fft.ifft2(np.fft.fft2(ch) * gauss).real
        mean_c = float(ch.mean())
        out[:, :, c] = ch - strength * (low - mean_c)
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def extract_road_mask(ground_bgr: np.ndarray) -> np.ndarray:
    """Detect Europe's gravel/dirt service tracks (east-west main track, north-south lane, NW driveway)
    from the scan orthomosaic while excluding grass, dark under-panel stripes, and bright white cabin pads.
    Returns float32 [0..1]."""
    h, w = ground_bgr.shape[:2]
    hsv = cv2.cvtColor(ground_bgr, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0].astype(np.float32)
    sat = hsv[:, :, 1].astype(np.float32)
    val = hsv[:, :, 2].astype(np.float32)

    # Gravel/dirt tracks are medium-bright neutral tan/grey (val 92..182, low sat) — exclude bright cabin concrete (>182)
    raw = (((sat < 64.0) & (val > 92.0) & (val < 182.0)) |
           ((hue < 25.0) & (sat < 90.0) & (val > 92.0) & (val < 178.0))).astype(np.uint8)
    # Exclude scan border stretch artifacts (outer 30 px) except NW driveway entrance.
    border = np.ones((h, w), np.uint8)
    border[:30, :] = 0
    border[-30:, :] = 0
    border[:, -25:] = 0
    border[int(h * 0.45):, :30] = 0
    raw &= border

    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    clean = cv2.morphologyEx(raw, cv2.MORPH_OPEN, k_open)
    clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, k_close)

    n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(clean)
    keep = np.zeros_like(clean)
    for cid in range(1, n_cc):
        if stats[cid, cv2.CC_STAT_AREA] >= 400:
            keep[labels == cid] = 1

    mask = cv2.GaussianBlur(keep.astype(np.float32), (21, 21), 5.5)
    return np.clip(mask * 1.15, 0.0, 0.85)


def prepare_textures(eu_dir: Path) -> dict[str, Path]:
    out_dir = eu_dir / 'grass_4k'
    out_dir.mkdir(parents=True, exist_ok=True)

    diff_src = GRASS_SRC / 'grass_ground_diff_4k.jpg'
    nor_src = GRASS_SRC / 'grass_ground_nor_gl_4k.exr'
    rough_src = GRASS_SRC / 'grass_ground_rough_4k.exr'
    for p in (diff_src, nor_src, rough_src):
        assert p.is_file(), f'Missing grass_ground_4k texture: {p}'

    # 1. 4K Seamless tonal-equalized grass diffuse
    diff_4k = cv2.imread(str(diff_src), cv2.IMREAD_COLOR)
    assert diff_4k is not None and diff_4k.shape[:2] == (4096, 4096)
    diff_eq = periodic_equalize(diff_4k, sigma=280.0, strength=0.55)
    gain_bgr = np.array([0.96, 1.08, 0.96], dtype=np.float32)
    diff_eq = np.clip(diff_eq.astype(np.float32) * gain_bgr, 0.0, 255.0).astype(np.uint8)
    diff_out = out_dir / 'grass_ground_diff_4k.jpg'
    cv2.imwrite(str(diff_out), diff_eq, [cv2.IMWRITE_JPEG_QUALITY, 94])

    # Heavily equalized seamless 1K horizon grass so distant 1800 m surround shows zero tiling stripes
    hor_1k = periodic_equalize(cv2.resize(diff_eq, (1024, 1024), interpolation=cv2.INTER_AREA), sigma=36.0, strength=0.92)
    hor_out = out_dir / 'grass_horizon_1k.jpg'
    cv2.imwrite(str(hor_out), hor_1k, [cv2.IMWRITE_JPEG_QUALITY, 88])

    # 2. 2K OpenGL normal map PNG from 4K EXR
    nor_exr = cv2.imread(str(nor_src), cv2.IMREAD_UNCHANGED)
    assert nor_exr is not None
    nor_2k = cv2.resize(nor_exr, (2048, 2048), interpolation=cv2.INTER_AREA)
    nor_u8 = np.clip(nor_2k * 255.0, 0.0, 255.0).astype(np.uint8)
    nor_out = out_dir / 'grass_ground_nor_2k.png'
    cv2.imwrite(str(nor_out), nor_u8)

    # 3. 2K Roughness map PNG from 4K EXR
    r_exr = cv2.imread(str(rough_src), cv2.IMREAD_UNCHANGED)
    assert r_exr is not None
    if r_exr.ndim == 3:
        r_exr = r_exr[:, :, 0]
    r_2k = cv2.resize(r_exr, (2048, 2048), interpolation=cv2.INTER_AREA)
    r_u8 = np.clip((0.76 + 0.22 * r_2k) * 255.0, 0.0, 255.0).astype(np.uint8)
    rough_out = out_dir / 'grass_ground_rough_2k.png'
    cv2.imwrite(str(rough_out), r_u8)

    # 4. Road mask & matte gravel-detailed road texture from Europe's scan ground.jpg
    ground_bgr = cv2.imread(str(eu_dir / 'ground.jpg'), cv2.IMREAD_COLOR)
    assert ground_bgr is not None
    road_mask = extract_road_mask(ground_bgr)
    road_mask_out = out_dir / 'road_mask.png'
    cv2.imwrite(str(road_mask_out), np.clip(road_mask * 255.0, 0.0, 255.0).astype(np.uint8))

    gh, gw = ground_bgr.shape[:2]
    rng = np.random.default_rng(100)
    grain1 = rng.normal(0.0, 10.0, (gh, gw, 1)).astype(np.float32)
    grain2 = cv2.resize(rng.normal(0.0, 8.0, (gh // 3, gw // 3, 1)).astype(np.float32), (gw, gh))[:, :, None]
    road_detail = np.clip(ground_bgr.astype(np.float32) + grain1 + grain2, 0.0, 255.0).astype(np.uint8)
    road_detail_out = out_dir / 'road_detail.jpg'
    cv2.imwrite(str(road_detail_out), road_detail, [cv2.IMWRITE_JPEG_QUALITY, 92])

    # 5. Composite 2048-wide Studio ground texture + compact 512x512 seamless tiles for Three.js PBR
    sh, sw = 1728, 2048
    tile_s = cv2.resize(diff_eq, (128, 128), interpolation=cv2.INTER_AREA)
    tiled = np.tile(tile_s, (sh // 128 + 2, sw // 128 + 2, 1))[:sh, :sw].astype(np.float32)
    scan_s = cv2.resize(ground_bgr, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32)
    scan_macro = cv2.GaussianBlur(scan_s, (51, 51), 16.0)
    macro_ratio = np.clip(scan_macro / np.maximum(scan_macro.mean(axis=(0, 1), keepdims=True), 1.0), 0.86, 1.15)
    grass_macro = np.clip(tiled * (0.68 + 0.32 * macro_ratio), 0.0, 255.0)
    rm_s = cv2.resize(road_mask, (sw, sh), interpolation=cv2.INTER_AREA)[:, :, None]
    rd_s = cv2.resize(road_detail, (sw, sh), interpolation=cv2.INTER_AREA).astype(np.float32)
    studio_comp = np.clip(grass_macro * (1.0 - rm_s) + rd_s * rm_s, 0.0, 255.0).astype(np.uint8)
    studio_ground_out = out_dir / 'ground_studio.jpg'
    cv2.imwrite(str(studio_ground_out), studio_comp, [cv2.IMWRITE_JPEG_QUALITY, 86])

    cv2.imwrite(str(out_dir / 'grass_tile_512.jpg'), cv2.resize(diff_eq, (512, 512), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])
    cv2.imwrite(str(out_dir / 'grass_nor_512.png'), cv2.resize(nor_u8, (512, 512), interpolation=cv2.INTER_AREA))
    cv2.imwrite(str(out_dir / 'grass_rough_512.jpg'), cv2.resize(r_u8, (512, 512), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 80])

    print(
        f'EUROPE_GRASS_TEX_OK road_frac={float((road_mask > 0.1).mean()):.4f} '
        f'diff={diff_out.stat().st_size // 1024}KB nor={nor_out.stat().st_size // 1024}KB '
        f'studio={studio_ground_out.stat().st_size // 1024}KB',
        flush=True,
    )
    return dict(
        diff=diff_out, hor=hor_out, nor=nor_out, rough=rough_out,
        road_mask=road_mask_out, road_detail=road_detail_out,
        studio_ground=studio_ground_out, road_mask_arr=road_mask,
    )


def build_pbr_grass_material(stage: Usd.Stage, path: str, tile_u: float, tile_v: float,
                             diff_rel: str, nor_rel: str | None = None, rough_rel: str | None = None,
                             rough_const: float = 0.90):
    T = Sdf.ValueTypeNames
    if stage.GetPrimAtPath(path):
        stage.RemovePrim(path)
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/surface')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('metallic', T.Float).Set(0.0)
    sh.CreateInput('ior', T.Float).Set(1.25)
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')

    uv = S.Shader.Define(stage, f'{path}/uv')
    uv.CreateIdAttr('UsdPrimvarReader_float2')
    uv.CreateInput('varname', T.Token).Set('st')

    xf = S.Shader.Define(stage, f'{path}/uvXform')
    xf.CreateIdAttr('UsdTransform2d')
    xf.CreateInput('in', T.Float2).ConnectToSource(uv.ConnectableAPI(), 'result')
    xf.CreateInput('scale', T.Float2).Set(Gf.Vec2f(float(tile_u), float(tile_v)))

    td = S.Shader.Define(stage, f'{path}/diffuse')
    td.CreateIdAttr('UsdUVTexture')
    td.CreateInput('file', T.Asset).Set(diff_rel)
    td.CreateInput('wrapS', T.Token).Set('repeat')
    td.CreateInput('wrapT', T.Token).Set('repeat')
    td.CreateInput('sourceColorSpace', T.Token).Set('sRGB')
    td.CreateInput('st', T.Float2).ConnectToSource(xf.ConnectableAPI(), 'result')
    sh.CreateInput('diffuseColor', T.Color3f).ConnectToSource(td.ConnectableAPI(), 'rgb')

    if nor_rel:
        tn = S.Shader.Define(stage, f'{path}/normal')
        tn.CreateIdAttr('UsdUVTexture')
        tn.CreateInput('file', T.Asset).Set(nor_rel)
        tn.CreateInput('wrapS', T.Token).Set('repeat')
        tn.CreateInput('wrapT', T.Token).Set('repeat')
        tn.CreateInput('sourceColorSpace', T.Token).Set('raw')
        tn.CreateInput('scale', T.Float4).Set(Gf.Vec4f(2.0, 2.0, 2.0, 1.0))
        tn.CreateInput('bias', T.Float4).Set(Gf.Vec4f(-1.0, -1.0, -1.0, 0.0))
        tn.CreateInput('st', T.Float2).ConnectToSource(xf.ConnectableAPI(), 'result')
        sh.CreateInput('normal', T.Normal3f).ConnectToSource(tn.ConnectableAPI(), 'rgb')

    if rough_rel:
        tr = S.Shader.Define(stage, f'{path}/rough')
        tr.CreateIdAttr('UsdUVTexture')
        tr.CreateInput('file', T.Asset).Set(rough_rel)
        tr.CreateInput('wrapS', T.Token).Set('repeat')
        tr.CreateInput('wrapT', T.Token).Set('repeat')
        tr.CreateInput('sourceColorSpace', T.Token).Set('raw')
        tr.CreateInput('st', T.Float2).ConnectToSource(xf.ConnectableAPI(), 'result')
        sh.CreateInput('roughness', T.Float).ConnectToSource(tr.ConnectableAPI(), 'r')
    else:
        sh.CreateInput('roughness', T.Float).Set(float(rough_const))
    return mat


def build_mtlx_grass_road_material(stage: Usd.Stage, path: str, tile_u: float, tile_v: float,
                                   diff_rel: str, nor_rel: str, rough_rel: str,
                                   road_diff_rel: str, road_mask_rel: str):
    """Opaque MaterialX UsdPreviewSurface blending tiled 4K PBR grass_ground with macro scan gravel roads.
    100% opaque (zero Fresnel puddle gloss), crisp 1.8 mm grass blades + 2K normal/roughness + feathered roads."""
    T = Sdf.ValueTypeNames
    if stage.GetPrimAtPath(path):
        stage.RemovePrim(path)
    mat = S.Material.Define(stage, path)

    # World [0..1] UV (for road_detail & road_mask) and tiled UV (for 4K grass PBR)
    uv0 = S.Shader.Define(stage, f'{path}/uv0')
    uv0.CreateIdAttr('ND_geompropvalue_vector2')
    uv0.CreateInput('geomprop', T.String).Set('st')

    uv_tile = S.Shader.Define(stage, f'{path}/uvTile')
    uv_tile.CreateIdAttr('ND_multiply_vector2')
    uv_tile.CreateInput('in1', T.Float2).ConnectToSource(uv0.ConnectableAPI(), 'out')
    uv_tile.CreateInput('in2', T.Float2).Set(Gf.Vec2f(float(tile_u), float(tile_v)))

    # 4K tiled grass diffuse (sRGB)
    img_grass = S.Shader.Define(stage, f'{path}/imgGrass')
    img_grass.CreateIdAttr('ND_image_color3')
    img_grass.CreateInput('file', T.Asset).Set(diff_rel)
    img_grass.GetInput('file').GetAttr().SetColorSpace('srgb_texture')
    img_grass.CreateInput('uaddressmode', T.String).Set('periodic')
    img_grass.CreateInput('vaddressmode', T.String).Set('periodic')
    img_grass.CreateInput('texcoord', T.Float2).ConnectToSource(uv_tile.ConnectableAPI(), 'out')

    # Macro gravel road diffuse (sRGB)
    img_road = S.Shader.Define(stage, f'{path}/imgRoad')
    img_road.CreateIdAttr('ND_image_color3')
    img_road.CreateInput('file', T.Asset).Set(road_diff_rel)
    img_road.GetInput('file').GetAttr().SetColorSpace('srgb_texture')
    img_road.CreateInput('uaddressmode', T.String).Set('clamp')
    img_road.CreateInput('vaddressmode', T.String).Set('clamp')
    img_road.CreateInput('texcoord', T.Float2).ConnectToSource(uv0.ConnectableAPI(), 'out')

    # Feathered road mask [0..0.85] (linear raw float)
    img_mask = S.Shader.Define(stage, f'{path}/imgMask')
    img_mask.CreateIdAttr('ND_image_float')
    img_mask.CreateInput('file', T.Asset).Set(road_mask_rel)
    img_mask.CreateInput('uaddressmode', T.String).Set('clamp')
    img_mask.CreateInput('vaddressmode', T.String).Set('clamp')
    img_mask.CreateInput('texcoord', T.Float2).ConnectToSource(uv0.ConnectableAPI(), 'out')

    # Smooth opaque diffuse blend: fg = road, bg = 4K grass
    mix_diff = S.Shader.Define(stage, f'{path}/mixDiffuse')
    mix_diff.CreateIdAttr('ND_mix_color3')
    mix_diff.CreateInput('fg', T.Color3f).ConnectToSource(img_road.ConnectableAPI(), 'out')
    mix_diff.CreateInput('bg', T.Color3f).ConnectToSource(img_grass.ConnectableAPI(), 'out')
    mix_diff.CreateInput('mix', T.Float).ConnectToSource(img_mask.ConnectableAPI(), 'out')

    # 2K tiled roughness blended smoothly to matte gravel (0.94) on roads
    img_rough = S.Shader.Define(stage, f'{path}/imgRough')
    img_rough.CreateIdAttr('ND_image_float')
    img_rough.CreateInput('file', T.Asset).Set(rough_rel)
    img_rough.CreateInput('uaddressmode', T.String).Set('periodic')
    img_rough.CreateInput('vaddressmode', T.String).Set('periodic')
    img_rough.CreateInput('texcoord', T.Float2).ConnectToSource(uv_tile.ConnectableAPI(), 'out')

    mix_rough = S.Shader.Define(stage, f'{path}/mixRough')
    mix_rough.CreateIdAttr('ND_mix_float')
    mix_rough.CreateInput('fg', T.Float).Set(0.94)
    mix_rough.CreateInput('bg', T.Float).ConnectToSource(img_rough.ConnectableAPI(), 'out')
    mix_rough.CreateInput('mix', T.Float).ConnectToSource(img_mask.ConnectableAPI(), 'out')

    # 2K tiled OpenGL normal map (tangent space)
    img_nor = S.Shader.Define(stage, f'{path}/imgNormal')
    img_nor.CreateIdAttr('ND_image_vector3')
    img_nor.CreateInput('file', T.Asset).Set(nor_rel)
    img_nor.CreateInput('uaddressmode', T.String).Set('periodic')
    img_nor.CreateInput('vaddressmode', T.String).Set('periodic')
    img_nor.CreateInput('texcoord', T.Float2).ConnectToSource(uv_tile.ConnectableAPI(), 'out')

    nor_map = S.Shader.Define(stage, f'{path}/normalMap')
    nor_map.CreateIdAttr('ND_normalmap')
    nor_map.CreateInput('in', T.Vector3f).ConnectToSource(img_nor.ConnectableAPI(), 'out')
    nor_map.CreateInput('scale', T.Float).Set(0.85)

    # MaterialX StandardSurface (matte outdoor meadow & gravel, low specular)
    surf = S.Shader.Define(stage, f'{path}/surface')
    surf.CreateIdAttr('ND_standard_surface_surfaceshader')
    surf.CreateInput('base', T.Float).Set(1.0)
    surf.CreateInput('base_color', T.Color3f).ConnectToSource(mix_diff.ConnectableAPI(), 'out')
    surf.CreateInput('specular', T.Float).Set(0.18)
    surf.CreateInput('specular_roughness', T.Float).ConnectToSource(mix_rough.ConnectableAPI(), 'out')
    surf.CreateInput('metalness', T.Float).Set(0.0)
    surf.CreateInput('normal', T.Vector3f).ConnectToSource(nor_map.ConnectableAPI(), 'out')

    mat.CreateSurfaceOutput('mtlx').ConnectToSource(surf.ConnectableAPI(), 'out')
    # Also wire a clean UsdPreviewSurface fallback (pure 4K grass PBR) for non-Mtlx viewers
    fb = build_pbr_grass_material(
        stage, f'{path}_UsdFallback', tile_u, tile_v, diff_rel, nor_rel, rough_rel,
    )
    mat.CreateSurfaceOutput().ConnectToSource(
        S.Shader.Get(stage, f'{path}_UsdFallback/surface').ConnectableAPI(), 'surface'
    )
    return mat


def upgrade_usd(eu_dir: Path, tex: dict):
    usdc = eu_dir / 'map.usdc'
    assert usdc.is_file(), usdc
    st = Usd.Stage.Open(str(usdc))
    T = Sdf.ValueTypeNames

    # Remove any prior floating /World/GroundRoad decal (avoid transparent glass reflection)
    for old_p in ('/World/GroundRoad', '/World/Looks/GroundRoad'):
        if st.GetPrimAtPath(old_p):
            st.RemovePrim(old_p)

    # Measure /World/Ground span from existing vertices (geometry & collider untouched!)
    g_prim = st.GetPrimAtPath('/World/Ground')
    assert g_prim, 'Missing /World/Ground'
    g_mesh = U.Mesh(g_prim)
    pts = np.asarray(g_mesh.GetPointsAttr().Get(), dtype=np.float32)
    span_x = float(pts[:, 0].max() - pts[:, 0].min())
    span_y = float(pts[:, 1].max() - pts[:, 1].min())
    tile_u = span_x / TILE_M
    tile_v = span_y / TILE_M

    # 1. Upgrade /World/Looks/Ground with opaque MaterialX 4K grass + feathered gravel roads (+ UsdPreviewSurface fallback)
    mat_ground = build_mtlx_grass_road_material(
        st, '/World/Looks/Ground', tile_u, tile_v,
        './grass_4k/grass_ground_diff_4k.jpg',
        './grass_4k/grass_ground_nor_2k.png',
        './grass_4k/grass_ground_rough_2k.png',
        './grass_4k/road_detail.jpg',
        './grass_4k/road_mask.png',
    )
    S.MaterialBindingAPI.Apply(g_prim).Bind(mat_ground)

    # 2. Upgrade /World/Horizon with seamless low-frequency-equalized meadow grass (45 m tile, zero stripes)
    h_prim = st.GetPrimAtPath('/World/Horizon')
    if h_prim:
        h_mesh = U.Mesh(h_prim)
        h_pts = np.asarray(h_mesh.GetPointsAttr().Get(), dtype=np.float32)
        h_uv = np.stack([(h_pts[:, 0] + 900.0) / 1800.0, (h_pts[:, 1] + 900.0) / 1800.0], axis=-1)
        U.PrimvarsAPI(h_mesh).CreatePrimvar('st', T.TexCoord2fArray, 'vertex').Set(
            Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(h_uv, 'f4'))
        )
        mat_hor = build_pbr_grass_material(
            st, '/World/Looks/Horizon', 1800.0 / 45.0, 1800.0 / 45.0,
            './grass_4k/grass_horizon_1k.jpg',
            rough_const=0.95,
        )
        S.MaterialBindingAPI.Apply(h_prim).Bind(mat_hor)

    st.GetRootLayer().Save()
    print(
        f'EUROPE_USD_GRASS_OK span=({span_x:.1f}x{span_y:.1f}m) tile={TILE_M}m '
        f'uv_rep=({tile_u:.2f},{tile_v:.2f}) mode=opaque_mtlx_grass_road',
        flush=True,
    )


def upgrade(eu_dir: Path):
    tex = prepare_textures(eu_dir)
    upgrade_usd(eu_dir, tex)


if __name__ == '__main__':
    upgrade(Path(sys.argv[1] if len(sys.argv) > 1 else 'data/maps/rc2/europe'))
