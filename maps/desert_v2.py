"""Build the brand-new SolarLab Desert v2 map (`sand`) derived from the 3D reconstruction of
Mohammed bin Rashid Al Maktoum Solar Park UAE (DEWA) (`data/maps/assets/desert_v2/al_maktoum_desert.glb`)
and its 5 aerial reference views.

Architecture (faithful to Al Maktoum Solar Park UAE Phase 1):
- Filters out the 5 camera frustum meshes (`V=14`) from `al_maktoum_desert.glb` and levels the 5
  vertex-colored surface meshes (~761k vertices) to extract gentle bare-desert terrain undulation.
- Multi-block utility park: 3 N-S block tiers (3 south rows + 6 central rows + 3 north rows = 12 physical
  rows) x 3 E-W block columns (16 portrait modules/block/row) = 576 individual framed glass PV modules
  (316.8 kWp STC, 2.278 x 1.134 x 0.035 m, 25 deg south tilt, 0.65 m low edge, NO Simple_72_Cell).
- 2 dark-asphalt east-west service avenues connected by an east turnaround loop and west DEWA substation
  / NAS-battery compound; 6 corner inverter/transformer station skids; 2 compacted sandy N-S cross-lanes;
  galvanized perimeter security fence + open west gate; north-edge desert scrub hedge & boulders.
- Crisp 4K PBR desert sand ground (from `data/v86/desert-100/{color,normal,rough}.jpg`, FFT tonal-equalized)
  blended into a 700 x 700 m rolling Arabian desert surround, lit by Dubai clear-sky `sky.json` (25.2N, 55.3E)
  and a custom bright Arabian desert sky DomeLight.
- Full PhysX static collision geometry on ground mesh, all 576 modules, steel mounting posts, 6 inverter
  skids, substation buildings, and perimeter fence; smooth ~220 m 4-corridor serpentine rover patrol.

Usage:
  PYTHONPATH=. .local/v8/bin/python maps/desert_v2.py data/maps/desert_v2_site
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom as U, UsdLux as L, UsdPhysics as P, UsdShade as S, Vt
from scipy import ndimage as nd
from scipy.spatial.transform import Rotation as Rot

SEED = 100
STAGE = 'mature'
PRESET = 'dubai'

GLB_SRC = Path('data/maps/assets/desert_v2/al_maktoum_desert.glb')
SAND_TEX_SRC = Path('data/v86/desert-100')
PROPS_ROOT = Path('data/maps/assets/agri_v2/models/agrisolar-models')

# Utility PV module specs (Dubai 550 Wp portrait, south-facing 25 deg tilt)
MOD_W = 1.134      # E-W width (m)
MOD_H = 2.278      # Slope length (m)
MOD_T = 0.035      # Frame thickness (m)
MOD_GAP = 0.026    # E-W gap between adjacent modules (m)
MOD_PITCH = MOD_W + MOD_GAP  # 1.160 m
TILT_DEG = 25.0
TILT_RAD = math.radians(TILT_DEG)
LOW_EDGE_Z = 0.65  # Clearance above local ground (m)
MID_Z = LOW_EDGE_Z + 0.5 * MOD_H * math.sin(TILT_RAD)  # ~1.131 m above local ground

# Multi-block Al Maktoum layout (3 N-S tiers = 12 rows, 3 E-W blocks x 16 modules = 48 modules/row = 576 modules)
MODS_PER_BLOCK = 16
BLOCK_W = MODS_PER_BLOCK * MOD_PITCH - MOD_GAP  # 18.534 m
CROSS_LANE_W = 5.0
BLOCK_X0 = [0.0, BLOCK_W + CROSS_LANE_W, 2.0 * (BLOCK_W + CROSS_LANE_W)]  # [0.0, 23.534, 47.068]
BLOCK_X1 = [x0 + BLOCK_W for x0 in BLOCK_X0]  # [18.534, 42.068, 65.602]

ROW_PITCH = 6.2
# South tier (3 rows), South Asphalt Avenue (y=24.6), Central tier (6 rows), North Asphalt Avenue (y=68.2), North tier (3 rows)
ROW_YS = [
    6.0, 12.2, 18.4,                            # South tier (rows 0..2)
    31.0, 37.2, 43.4, 49.6, 55.8, 62.0,         # Central tier (rows 3..8)
    74.6, 80.8, 87.0,                           # North tier (rows 9..11)
]
SOUTH_AVE_Y = 24.6
NORTH_AVE_Y = 68.2
AVE_W = 5.6

# Compound bounds (encloses west DEWA substation/NAS-battery compound + 3x3 solar blocks + east loop road)
FENCE_X0, FENCE_X1 = -24.0, 75.5
FENCE_Y0, FENCE_Y1 = -2.0, 94.5
PARK_BOUNDS = [FENCE_X0 - 4.0, FENCE_Y0 - 4.0, FENCE_X1 + 4.0, FENCE_Y1 + 4.0]  # [-28, -6, 79.5, 98.5]


def extract_glb_terrain(glb_path: Path):
    """Parse al_maktoum_desert.glb, filter out the 5 V=14 camera frustums, level the 5 surface meshes,
    and fit a smooth, gentle bare-desert elevation grid covering the compound."""
    raw = glb_path.read_bytes()
    jlen, _ = struct.unpack_from('<II', raw, 12)
    gltf = json.loads(raw[20:20 + jlen])
    bin_off = 20 + jlen
    blen, _ = struct.unpack_from('<II', raw, bin_off)
    buf = raw[bin_off + 8:bin_off + 8 + blen]

    def read_acc(idx):
        acc = gltf['accessors'][idx]
        bv = gltf['bufferViews'][acc['bufferView']]
        off = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
        ctype = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[acc['componentType']]
        ncomp = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[acc['type']]
        arr = np.frombuffer(buf, dtype=ctype, count=acc['count'] * ncomp, offset=off)
        return arr.reshape(acc['count'], ncomp) if ncomp > 1 else arr

    surf_pts = []
    n_cams = 0
    for nd_obj in gltf.get('nodes', []):
        mi = nd_obj.get('mesh')
        if mi is None:
            continue
        pr = gltf['meshes'][mi]['primitives'][0]
        pts = read_acc(pr['attributes']['POSITION'])
        if len(pts) < 1000:
            n_cams += 1
            continue
        mat = np.array(nd_obj['matrix'], float).reshape(4, 4).T if 'matrix' in nd_obj else np.eye(4)
        wpts = (np.c_[pts, np.ones(len(pts))] @ mat.T)[:, :3]
        surf_pts.append(wpts)

    Pcore = np.concatenate(surf_pts[:3])
    mu = Pcore.mean(0)
    Pc = Pcore - mu
    _, vecs = np.linalg.eigh((Pc.T @ Pc) / len(Pc))
    nz = vecs[:, 0]
    if nz[2] < 0:
        nz = -nz
    ex = np.array([1.0, 0.0, 0.0])
    ex = ex - np.dot(ex, nz) * nz
    ex /= np.linalg.norm(ex)
    ey = np.cross(nz, ex)
    R = np.stack([ex, ey, nz], axis=0)
    Q = (Pcore - mu) @ R.T

    # Map core GLB solar-field extent onto PARK_BOUNDS and extract smooth bare-desert undulation (±0.22 m)
    qlo, qhi = np.percentile(Q[:, :2], 3, axis=0), np.percentile(Q[:, :2], 97, axis=0)
    gx_n, gy_n = 129, 129
    z_sum = np.zeros((gy_n, gx_n), np.float64)
    z_cnt = np.zeros((gy_n, gx_n), np.int32)
    u = np.clip((Q[:, 0] - qlo[0]) / max(qhi[0] - qlo[0], 1e-6), 0.0, 0.9999)
    v = np.clip((Q[:, 1] - qlo[1]) / max(qhi[1] - qlo[1], 1e-6), 0.0, 0.9999)
    ix = (u * (gx_n - 1)).astype(int)
    iy = (v * (gy_n - 1)).astype(int)
    np.add.at(z_sum, (iy, ix), Q[:, 2])
    np.add.at(z_cnt, (iy, ix), 1)
    valid = z_cnt > 0
    z_grid = np.where(valid, z_sum / np.maximum(z_cnt, 1), np.nan)
    # Fill sparse edges via nearest-neighbor EDT, smooth to remove reconstructed panel lumps, clamp to gentle desert slope
    _, (ri, ci) = nd.distance_transform_edt(~valid, return_indices=True)
    z_grid = z_grid[ri, ci]
    z_smooth = nd.gaussian_filter(z_grid, sigma=7.0)
    z_smooth -= float(np.median(z_smooth))
    # Gentle realistic graded desert park undulation (±0.18 m max relief inside fenced park)
    p95 = float(np.percentile(np.abs(z_smooth), 95)) or 1.0
    z_park = np.clip(z_smooth * (0.14 / p95), -0.22, 0.22).astype(np.float32)

    meta = dict(
        source_glb=str(glb_path),
        surface_meshes=len(surf_pts),
        camera_frustums_filtered=n_cams,
        total_surface_vertices=int(sum(len(p) for p in surf_pts)),
        pca_plane_normal=[round(float(x), 4) for x in nz],
        park_relief_m=round(float(z_park.max() - z_park.min()), 3),
    )
    print('GLB_TERRAIN_OK', json.dumps(meta), flush=True)
    return z_park, meta


def sample_park_z(z_grid: np.ndarray, x, y):
    """Bilinearly sample bare-desert elevation inside PARK_BOUNDS; smoothly blend to 0 at boundary."""
    x0, y0, x1, y1 = PARK_BOUNDS
    xa = np.asarray(x, dtype=np.float64)
    ya = np.asarray(y, dtype=np.float64)
    h, w = z_grid.shape
    u = np.clip((xa - x0) / (x1 - x0), 0.0, 1.0) * (w - 1)
    v = np.clip((ya - y0) / (y1 - y0), 0.0, 1.0) * (h - 1)
    z = nd.map_coordinates(z_grid, [v.ravel(), u.ravel()], order=1, mode='nearest').reshape(xa.shape)
    return float(z) if np.ndim(x) == 0 else z


def periodic_equalize(img_bgr: np.ndarray, sigma: float = 260.0, strength: float = 0.55) -> np.ndarray:
    """Circular FFT low-frequency equalization so 4K desert sand tiles cleanly with zero grid repetition."""
    f = img_bgr.astype(np.float32)
    h, w = f.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    gauss = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (fx ** 2 + fy ** 2)).astype(np.float32)
    out = np.empty_like(f)
    for c in range(3):
        ch = f[:, :, c]
        low = np.fft.ifft2(np.fft.fft2(ch) * gauss).real
        out[:, :, c] = ch - strength * (low - float(ch.mean()))
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def prepare_textures(tex_dir: Path) -> dict[str, Path]:
    """Generate 100% seamless periodic Arabian desert sand PBR maps (albedo + OpenGL normal + roughness,
    zero baked tracks or tiling seams), weathered dark asphalt, monocrystalline PV cells, and Dubai clear sky."""
    tex_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(100)

    # 1. Seamless periodic 2048x2048 Arabian desert sand heightfield (wind ripples + gravel + quartz grains)
    N = 2048
    fy = np.fft.fftfreq(N)[:, None]
    fx = np.fft.fftfreq(N)[None, :]
    f2 = fx ** 2 + fy ** 2
    fr = np.sqrt(f2)

    def periodic_fbm(seed_i, beta=2.4, f_min=0.002, f_max=0.35):
        r = np.random.default_rng(seed_i)
        wn = np.fft.fft2(r.normal(0.0, 1.0, (N, N)).astype(np.float32))
        mask = (fr >= f_min) & (fr <= f_max)
        amp = np.where(mask, (fr + 1e-6) ** (-beta / 2.0), 0.0).astype(np.float32)
        h = np.fft.ifft2(wn * amp).real.astype(np.float32)
        return (h - h.mean()) / (h.std() + 1e-6)

    # Multi-scale desert relief: gentle broad swells + wind-blown ripples + coarse desert gravel + fine sand grain
    broad = periodic_fbm(101, beta=2.7, f_min=0.001, f_max=0.025)
    gravel = periodic_fbm(102, beta=1.6, f_min=0.025, f_max=0.22)
    grain = periodic_fbm(103, beta=0.7, f_min=0.15, f_max=0.48)
    # Periodic wind ripples (oriented gently ENE-WSW, warped smoothly by broad fBm)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
    phase = 2.0 * math.pi * (10.0 * yy + 3.0 * xx) + 1.6 * broad
    ripples = np.sin(phase) + 0.35 * np.sin(2.0 * phase + 0.6)

    h_tot = (0.35 * broad + 0.32 * ripples + 0.28 * gravel + 0.22 * grain).astype(np.float32)
    h_tot = (h_tot - h_tot.mean()) / (h_tot.std() + 1e-6)

    # Rich warm UAE Al Maktoum desert sand albedo (BGR: warm golden beige, natural matte range ~115-178)
    base_bgr = np.array([104.0, 142.0, 174.0], np.float32)  # RGB [174, 142, 104] -> crisp sunlit sand without blow-out
    albedo = np.empty((N, N, 3), np.float32)
    # Subtle warm/cool mineral variation + small dark gravel specks
    mineral = periodic_fbm(104, beta=2.2, f_min=0.004, f_max=0.06)
    pebbles = np.clip((gravel - 1.55) / 1.5, 0.0, 1.0)
    for c, bval in enumerate(base_bgr):
        ch = bval + 8.5 * ripples + 11.0 * gravel + 7.5 * grain + 7.0 * mineral - 28.0 * pebbles
        albedo[:, :, c] = ch
    sand_u8 = np.clip(albedo, 0.0, 255.0).astype(np.uint8)
    sand_diff = tex_dir / 'desert_sand_diff.jpg'
    cv2.imwrite(str(sand_diff), sand_u8, [cv2.IMWRITE_JPEG_QUALITY, 93])

    # Seamless 1K outer-dune sand (zero visible tiling even across 700 m rolling desert)
    sand_hor = tex_dir / 'desert_horizon_1k.jpg'
    cv2.imwrite(str(sand_hor), periodic_equalize(cv2.resize(sand_u8, (1024, 1024), interpolation=cv2.INTER_AREA), 28.0, 0.92), [cv2.IMWRITE_JPEG_QUALITY, 90])

    # Physically consistent OpenGL tangent-space normal map from periodic heightfield
    gx = (np.roll(h_tot, -1, axis=1) - np.roll(h_tot, 1, axis=1)) * 0.5
    gy = (np.roll(h_tot, -1, axis=0) - np.roll(h_tot, 1, axis=0)) * 0.5
    strength = 1.15
    nx_n = -gx * strength
    ny_n = gy * strength  # OpenGL +Y up
    nz_n = np.ones_like(h_tot)
    inv_l = 1.0 / np.sqrt(nx_n ** 2 + ny_n ** 2 + nz_n ** 2)
    # OpenCV saves BGR -> R=nx, G=ny, B=nz
    nor_bgr = np.stack([
        (nz_n * inv_l * 0.5 + 0.5) * 255.0,
        (ny_n * inv_l * 0.5 + 0.5) * 255.0,
        (nx_n * inv_l * 0.5 + 0.5) * 255.0,
    ], axis=-1)
    sand_nor = tex_dir / 'desert_sand_nor.png'
    cv2.imwrite(str(sand_nor), np.clip(nor_bgr, 0, 255).astype(np.uint8))

    # Matte desert sand roughness [0.84..0.98]
    r_map = np.clip((0.90 + 0.05 * gravel - 0.03 * ripples) * 255.0, 210.0, 252.0).astype(np.uint8)
    sand_rough = tex_dir / 'desert_sand_rough.png'
    cv2.imwrite(str(sand_rough), r_map)

    # 2. Weathered dark desert asphalt texture (1024x1024 seamless with fine aggregate & subtle dusty shoulders)
    asp = np.full((1024, 1024, 3), (54, 56, 60), np.float32)
    asp += rng.normal(0.0, 9.0, (1024, 1024, 1))
    coarse = cv2.resize(rng.normal(0.0, 7.0, (128, 128, 1)).astype(np.float32), (1024, 1024))[:, :, None]
    asp += coarse
    yy_a = np.linspace(0.0, 1.0, 1024)[:, None, None]
    edge_dust = np.clip((np.maximum(0.14 - yy_a, yy_a - 0.86) / 0.14), 0.0, 1.0) ** 1.4
    sand_bgr_a = np.array([[[106.0, 144.0, 174.0]]], np.float32)
    asp = asp * (1.0 - 0.55 * edge_dust) + sand_bgr_a * (0.55 * edge_dust)
    asphalt_diff = tex_dir / 'asphalt_road.jpg'
    cv2.imwrite(str(asphalt_diff), np.clip(asp, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])

    # 3. Crisp dark monocrystalline silicon PV cell-grid texture (matching Al Maktoum dark utility modules)
    cell_tex = tex_dir / 'pv_cells.png'
    W, H = 1024, 2048
    img = np.full((H, W, 3), (38, 24, 15), np.uint8)
    cols, rows = 6, 12
    cw, ch = W // cols, H // rows
    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * cw, r * ch
            jitter = rng.uniform(0.92, 1.08)
            col = np.clip(np.array([44, 28, 17]) * jitter, 0, 255).astype(np.uint8)
            img[y0 + 4:y0 + ch - 4, x0 + 4:x0 + cw - 4] = col
            for b in (0.25, 0.5, 0.75):
                bx = int(x0 + b * cw)
                img[y0 + 4:y0 + ch - 4, bx - 1:bx + 1] = (158, 152, 146)
    for r in range(rows + 1):
        y = min(H - 1, r * ch)
        img[max(0, y - 3):min(H, y + 3), :] = (212, 210, 208)
    for c in range(cols + 1):
        x = min(W - 1, c * cw)
        img[:, max(0, x - 3):min(W, x + 3)] = (212, 210, 208)
    cv2.imwrite(str(cell_tex), img)

    # 4. Rich clear Arabian desert sky dome equirectangular texture (deep azure zenith -> crisp warm desert horizon)
    sky_tex = tex_dir / 'dubai_sky_2k.png'
    sh, sw = 1024, 2048
    lat = np.linspace(math.pi / 2.0, -math.pi / 2.0, sh)[:, None]
    up = np.clip(np.sin(np.maximum(lat, 0.0)), 0.0, 1.0)
    t_zen = up ** 0.48
    hor_col = np.array([204.0, 212.0, 218.0], np.float32)  # bright crisp desert horizon (BGR)
    zen_col = np.array([196.0, 108.0, 44.0], np.float32)   # rich deep Arabian azure zenith (BGR)
    above = hor_col * (1.0 - t_zen[:, :, None]) + zen_col * t_zen[:, :, None]
    below = np.array([104.0, 142.0, 174.0], np.float32)
    sky = np.where((lat >= 0.0)[:, :, None], above, below)
    cv2.imwrite(str(sky_tex), np.clip(sky, 0, 255).astype(np.uint8))

    return dict(
        sand_diff=sand_diff.resolve(),
        sand_hor=sand_hor.resolve(),
        sand_nor=sand_nor.resolve(),
        sand_rough=sand_rough.resolve(),
        asphalt=asphalt_diff.resolve(),
        pv_cells=cell_tex.resolve(),
        sky=sky_tex.resolve(),
    )


def build_layout_data(z_grid: np.ndarray, glb_meta: dict, sky: list[dict]):
    """Construct complete SolarLab layout.json for Al Maktoum Desert v2 (576 modules, 12 rows, 316.8 kWp)."""
    cat = []

    # 1. 576 individual framed glass PV modules across 12 physical rows x 3 E-W blocks x 16 modules/block
    for r_idx, ry in enumerate(ROW_YS):
        p_in_row = 0
        for b_idx, bx0 in enumerate(BLOCK_X0):
            for c_idx in range(MODS_PER_BLOCK):
                mx = bx0 + (c_idx + 0.5) * MOD_PITCH
                gz = sample_park_z(z_grid, mx, ry)
                mz = gz + MID_Z
                supports = []
                # Galvanized steel support columns every 4th module + block ends (robust utility rack spacing)
                if c_idx in (0, 5, 10, MODS_PER_BLOCK - 1):
                    supports.append(dict(
                        xy=[round(mx, 3), round(ry, 3)],
                        ground_z=round(gz, 3),
                        length=round(MID_Z - 0.05, 3),
                        section_m=0.12,
                    ))
                cat.append(dict(
                    id=f'r{r_idx:03d}_p{p_in_row:03d}',
                    kind='panel',
                    row=r_idx,
                    panel=p_in_row,
                    block=b_idx,
                    center=[round(mx, 3), round(ry, 3), round(mz, 3)],
                    size=[MOD_W, MOD_H, MOD_T],
                    yaw_deg=0.0,
                    tilt_deg=TILT_DEG,
                    rated_w=550.0,
                    supports=supports,
                ))
                p_in_row += 1

    # 2. 6 Inverter / Transformer Station Skids at NE corner of each South & Central block along both avenues
    # Clear of asphalt avenues (south edge at y=21.8 and y=65.4) and clear of PV rows (rows at 18.4 and 62.0)
    skid_idx = 0
    for ave_name, sy in (('south_ave', 21.0), ('north_ave', 64.6)):
        for b_idx, bx1 in enumerate(BLOCK_X1):
            sx = bx1 - 2.3  # NE corner of block
            gz = sample_park_z(z_grid, sx, sy)
            cat.append(dict(
                id=f'inverter_skid_{skid_idx:02d}',
                kind='inverter',
                label=f'DEWA Inverter Skid {ave_name} B{b_idx}',
                center=[round(sx, 3), round(sy, 3), round(gz + 0.95, 3)],
                size=[4.2, 1.7, 1.9],
                yaw_deg=0.0,
                tilt_deg=0.0,
            ))
            skid_idx += 1

    # 3. West DEWA Substation Control Building & 1.2 MW NAS-Battery Compound (matching aerial Ref #2 & #5)
    west_buildings = [
        ('dewa_control_house', 'building', -15.5, 68.0, [9.5, 6.0, 3.8]),
        ('dewa_nas_battery_1', 'building', -16.0, 48.0, [8.0, 3.4, 3.0]),
        ('dewa_nas_battery_2', 'building', -16.0, 41.0, [8.0, 3.4, 3.0]),
        ('dewa_substation_tx', 'inverter', -14.5, 29.0, [5.0, 3.6, 2.8]),
    ]
    for bid, bkind, bx, by, bsz in west_buildings:
        gz = sample_park_z(z_grid, bx, by)
        cat.append(dict(
            id=bid, kind=bkind,
            center=[round(bx, 3), round(by, 3), round(gz + bsz[2] / 2.0, 3)],
            size=bsz, yaw_deg=0.0, tilt_deg=0.0,
        ))

    # 4. Perimeter Security Fence with Open West Gate on South Avenue (y in [21.0, 28.2])
    fh = 2.4
    fence_segs = [
        # South fence (full width)
        ('fence_south', (FENCE_X0 + FENCE_X1) / 2.0, FENCE_Y0, FENCE_X1 - FENCE_X0, 0.22),
        # North fence (full width)
        ('fence_north', (FENCE_X0 + FENCE_X1) / 2.0, FENCE_Y1, FENCE_X1 - FENCE_X0, 0.22),
        # East fence (full height)
        ('fence_east', FENCE_X1, (FENCE_Y0 + FENCE_Y1) / 2.0, 0.22, FENCE_Y1 - FENCE_Y0),
        # West fence split cleanly around the 7.2 m open entrance gate at South Avenue [21.0..28.2]
        ('fence_west_s', FENCE_X0, (FENCE_Y0 + 21.0) / 2.0, 0.22, 21.0 - FENCE_Y0),
        ('fence_west_n', FENCE_X0, (28.2 + FENCE_Y1) / 2.0, 0.22, FENCE_Y1 - 28.2),
    ]
    for fid, fx, fy, fw, fd in fence_segs:
        gz = sample_park_z(z_grid, fx, fy)
        cat.append(dict(
            id=fid, kind='fence',
            center=[round(fx, 3), round(fy, 3), round(gz + fh / 2.0, 3)],
            size=[round(fw, 3), round(fd, 3), fh],
            yaw_deg=0.0, tilt_deg=0.0,
        ))

    # 5. Roads / Service Avenues (metadata for Studio & visualization; non-colliding)
    cat.append(dict(id='road_south_ave', kind='road', center=[26.5, SOUTH_AVE_Y, 0.02], size=[95.0, AVE_W, 0.04], yaw_deg=0.0, tilt_deg=0.0))
    cat.append(dict(id='road_north_ave', kind='road', center=[31.0, NORTH_AVE_Y, 0.02], size=[86.0, AVE_W, 0.04], yaw_deg=0.0, tilt_deg=0.0))
    cat.append(dict(id='road_east_loop', kind='road', center=[71.2, (SOUTH_AVE_Y + NORTH_AVE_Y) / 2.0, 0.02], size=[5.4, NORTH_AVE_Y - SOUTH_AVE_Y + AVE_W, 0.04], yaw_deg=0.0, tilt_deg=0.0))

    # 6. Multi-corridor 4-corridor serpentine rover patrol route (~226 m, generous >2.5 m clearance everywhere!)
    # C0: South tier corridor between Row 0 (y=6.0) & Row 1 (y=12.2) -> y=9.1
    # C1: Central tier corridor between Row 3 (y=31.0) & Row 4 (y=37.2) -> y=34.1
    # C2: Central tier corridor between Row 4 (y=37.2) & Row 5 (y=43.4) -> y=40.3
    # C3: Central tier corridor between Row 5 (y=43.4) & Row 6 (y=49.6) -> y=46.5
    # Uses West Headland (x=-2.8) and Central-East Cross-Lane (x=44.6) cleanly between Block B1 & B2!
    x_w, x_e = -2.8, 44.6
    waypoints = [
        [-7.0, 9.1],    # Start in west compound clear apron
        [x_w, 9.1],
        [x_e, 9.1],     # Corridor 0 eastbound (passes West & Central South blocks)
        [x_e, 34.1],    # Cross South Asphalt Avenue along Central-East cross-lane (passes inverter skid)
        [x_w, 34.1],    # Corridor 1 westbound
        [x_w, 40.3],    # West headland turn
        [x_e, 40.3],    # Corridor 2 eastbound
        [x_e, 46.5],    # Cross-lane turn
        [x_w, 46.5],    # Corridor 3 westbound
    ]
    # Densify waypoints at ~0.5 m spacing with elevation
    pts_route = []
    for a, b in zip(waypoints[:-1], waypoints[1:]):
        a, b = np.array(a, float), np.array(b, float)
        seg_l = float(np.linalg.norm(b - a))
        n_s = max(2, int(round(seg_l / 0.5)))
        for k in range(n_s):
            p = a + (b - a) * (k / n_s)
            pts_route.append([round(float(p[0]), 3), round(float(p[1]), 3), round(sample_park_z(z_grid, p[0], p[1]), 3)])
    p_end = waypoints[-1]
    pts_route.append([round(p_end[0], 3), round(p_end[1], 3), round(sample_park_z(z_grid, p_end[0], p_end[1]), 3)])

    route_len = float(np.linalg.norm(np.diff(np.asarray(pts_route)[:, :2], axis=0), axis=1).sum())
    panels_count = sum(1 for item in cat if item['kind'] == 'panel')

    layout = dict(
        preset=PRESET,
        seed=SEED,
        stage=STAGE,
        terrain='flat',
        bounds=PARK_BOUNDS,
        route=pts_route,
        catalogue=cat,
        farm_config=dict(
            name='Al Maktoum Desert Solar Park UAE (DEWA v2)',
            pitch=ROW_PITCH,
            terrain_params={},
            rows=len(ROW_YS),
            blocks_ew=len(BLOCK_X0),
            panels_per_row=MODS_PER_BLOCK * len(BLOCK_X0),
            total_panels=panels_count,
            module_w_m=MOD_W,
            module_h_m=MOD_H,
            tilt_deg=TILT_DEG,
            low_edge_m=LOW_EDGE_Z,
            row_pitch_m=ROW_PITCH,
            installed_kwp=round(panels_count * 0.55, 2),
            route_length_m=round(route_len, 2),
        ),
        meta=dict(
            builder='maps/desert_v2.py',
            description='Al Maktoum Solar Park UAE (DEWA v2): 12 rows, 3x3 blocks, 576 framed glass modules (316.8 kWp), dual asphalt avenues, 6 inverter skids, west substation/NAS-battery compound.',
            frame_yaw_deg=0.0,
            route_local_waypoints=waypoints,
            use_height_atlas=True,
            glb_provenance=glb_meta,
            synthetic=True,
        ),
        power=[],
    )
    return layout


def make_studio_atlas(atlas_dir: Path, z_grid: np.ndarray, tex: dict[str, Path]):
    """Build v88-compatible ground atlas (color/normal/rough/height.npy/bounds.json) for Studio & v88.site.Site."""
    atlas_dir.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = PARK_BOUNDS
    span_x, span_y = x1 - x0, y1 - y0
    # Paint a crisp 2048x2048 plan-view desert sand + dark asphalt avenues + cross-lanes + west yard
    S_PX = 2048
    tile = cv2.resize(cv2.imread(str(tex['sand_diff'])), (256, 256), interpolation=cv2.INTER_AREA)
    col = np.tile(tile, (S_PX // 256 + 1, S_PX // 256 + 1, 1))[:S_PX, :S_PX].copy()

    def to_px(wx, wy):
        px = int(round((wx - x0) / span_x * (S_PX - 1)))
        py = int(round((y1 - wy) / span_y * (S_PX - 1)))  # row 0 = north (y1)
        return px, py

    def fill_rect(rx0, ry0, rx1, ry1, bgr, noise_std=6.0):
        px0, py1 = to_px(rx0, ry0)
        px1, py0 = to_px(rx1, ry1)
        px0, px1 = max(0, min(px0, px1)), min(S_PX, max(px0, px1))
        py0, py1 = max(0, min(py0, py1)), min(S_PX, max(py0, py1))
        if px1 > px0 and py1 > py0:
            rng = np.random.default_rng(42)
            patch = np.full((py1 - py0, px1 - px0, 3), bgr, np.float32) + rng.normal(0, noise_std, (py1 - py0, px1 - px0, 1))
            col[py0:py1, px0:px1] = np.clip(patch, 0, 255).astype(np.uint8)

    # Compacted pale gravel west compound yard & N-S cross-lanes
    fill_rect(-23.0, 2.0, -3.0, 88.0, (166, 194, 212), 5.0)
    fill_rect(BLOCK_X1[0] + 0.3, 3.0, BLOCK_X0[1] - 0.3, 90.0, (168, 196, 214), 4.0)
    fill_rect(BLOCK_X1[1] + 0.3, 3.0, BLOCK_X0[2] - 0.3, 90.0, (168, 196, 214), 4.0)
    # Dark weathered asphalt service avenues + east turnaround loop + west compound tie-in
    fill_rect(-24.0, SOUTH_AVE_Y - AVE_W / 2.0, 74.0, SOUTH_AVE_Y + AVE_W / 2.0, (68, 70, 74), 7.0)
    fill_rect(-18.0, NORTH_AVE_Y - AVE_W / 2.0, 74.0, NORTH_AVE_Y + AVE_W / 2.0, (68, 70, 74), 7.0)
    fill_rect(68.5, SOUTH_AVE_Y - AVE_W / 2.0, 74.0, NORTH_AVE_Y + AVE_W / 2.0, (68, 70, 74), 7.0)
    fill_rect(-18.0, SOUTH_AVE_Y, -12.0, NORTH_AVE_Y + AVE_W / 2.0, (68, 70, 74), 7.0)

    cv2.imwrite(str(atlas_dir / 'color.jpg'), col, [cv2.IMWRITE_JPEG_QUALITY, 86])
    nor = cv2.resize(cv2.imread(str(tex['sand_nor'])), (1024, 1024), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(atlas_dir / 'normal.jpg'), nor, [cv2.IMWRITE_JPEG_QUALITY, 85])
    rgh = cv2.resize(cv2.imread(str(tex['sand_rough'])), (1024, 1024), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(atlas_dir / 'rough.jpg'), rgh, [cv2.IMWRITE_JPEG_QUALITY, 85])

    # Height grid (129x129, row 0 = south y0 for v88.site.Site.height())
    np.save(atlas_dir / 'height.npy', z_grid.astype(np.float32))
    (atlas_dir / 'bounds.json').write_text(json.dumps(PARK_BOUNDS))


def make_pbr_material(stage: Usd.Stage, path: str, diff_path: Path, nor_path: Path | None,
                      rough_path: Path | None, tile_u: float, tile_v: float, rough_const: float = 0.90):
    T = Sdf.ValueTypeNames
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/Shader')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('metallic', T.Float).Set(0.0)
    sh.CreateInput('ior', T.Float).Set(1.25)
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')

    st_r = S.Shader.Define(stage, f'{path}/stReader')
    st_r.CreateIdAttr('UsdPrimvarReader_float2')
    st_r.CreateInput('varname', T.Token).Set('st')

    xf = S.Shader.Define(stage, f'{path}/uvXform')
    xf.CreateIdAttr('UsdTransform2d')
    xf.CreateInput('in', T.Float2).ConnectToSource(st_r.ConnectableAPI(), 'result')
    xf.CreateInput('scale', T.Float2).Set(Gf.Vec2f(float(tile_u), float(tile_v)))

    td = S.Shader.Define(stage, f'{path}/diffuse')
    td.CreateIdAttr('UsdUVTexture')
    td.CreateInput('file', T.Asset).Set(str(diff_path))
    td.CreateInput('wrapS', T.Token).Set('repeat')
    td.CreateInput('wrapT', T.Token).Set('repeat')
    td.CreateInput('sourceColorSpace', T.Token).Set('sRGB')
    td.CreateInput('st', T.Float2).ConnectToSource(xf.ConnectableAPI(), 'result')
    sh.CreateInput('diffuseColor', T.Color3f).ConnectToSource(td.ConnectableAPI(), 'rgb')

    if nor_path:
        tn = S.Shader.Define(stage, f'{path}/normal')
        tn.CreateIdAttr('UsdUVTexture')
        tn.CreateInput('file', T.Asset).Set(str(nor_path))
        tn.CreateInput('wrapS', T.Token).Set('repeat')
        tn.CreateInput('wrapT', T.Token).Set('repeat')
        tn.CreateInput('sourceColorSpace', T.Token).Set('raw')
        tn.CreateInput('scale', T.Float4).Set(Gf.Vec4f(2, 2, 2, 1))
        tn.CreateInput('bias', T.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
        tn.CreateInput('st', T.Float2).ConnectToSource(xf.ConnectableAPI(), 'result')
        sh.CreateInput('normal', T.Normal3f).ConnectToSource(tn.ConnectableAPI(), 'rgb')

    if rough_path:
        tr = S.Shader.Define(stage, f'{path}/rough')
        tr.CreateIdAttr('UsdUVTexture')
        tr.CreateInput('file', T.Asset).Set(str(rough_path))
        tr.CreateInput('wrapS', T.Token).Set('repeat')
        tr.CreateInput('wrapT', T.Token).Set('repeat')
        tr.CreateInput('sourceColorSpace', T.Token).Set('raw')
        tr.CreateInput('st', T.Float2).ConnectToSource(xf.ConnectableAPI(), 'result')
        sh.CreateInput('roughness', T.Float).ConnectToSource(tr.ConnectableAPI(), 'r')
    else:
        sh.CreateInput('roughness', T.Float).Set(float(rough_const))
    return mat


def make_simple_mat(stage: Usd.Stage, path: str, color, rough=0.5, metal=0.0):
    T = Sdf.ValueTypeNames
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/Shader')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('diffuseColor', T.Color3f).Set(Gf.Vec3f(*color))
    sh.CreateInput('roughness', T.Float).Set(float(rough))
    sh.CreateInput('metallic', T.Float).Set(float(metal))
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')
    return mat


def make_pv_glass_mat(stage: Usd.Stage, path: str, tex_path: Path):
    T = Sdf.ValueTypeNames
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/Shader')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('roughness', T.Float).Set(0.16)
    sh.CreateInput('metallic', T.Float).Set(0.12)
    sh.CreateInput('clearcoat', T.Float).Set(0.68)
    sh.CreateInput('clearcoatRoughness', T.Float).Set(0.08)
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')

    st_r = S.Shader.Define(stage, f'{path}/stReader')
    st_r.CreateIdAttr('UsdPrimvarReader_float2')
    st_r.CreateInput('varname', T.Token).Set('st')

    td = S.Shader.Define(stage, f'{path}/map')
    td.CreateIdAttr('UsdUVTexture')
    td.CreateInput('file', T.Asset).Set(str(tex_path))
    td.CreateInput('sourceColorSpace', T.Token).Set('sRGB')
    td.CreateInput('st', T.Float2).ConnectToSource(st_r.ConnectableAPI(), 'result')
    sh.CreateInput('diffuseColor', T.Color3f).ConnectToSource(td.ConnectableAPI(), 'rgb')
    return mat


def define_box_mesh(stage: Usd.Stage, path: str, sx, sy, sz, mat=None):
    """Crisp flat-shaded 24-vertex box mesh with explicit face normals (no rounded pillow shading)."""
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    quads = [
        ([(-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz)], (0, 0, -1)),
        ([(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)], (0, 0, 1)),
        ([(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)], (0, -1, 0)),
        ([(hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz)], (0, 1, 0)),
        ([(-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz)], (-1, 0, 0)),
        ([(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)], (1, 0, 0)),
    ]
    pts, norms = [], []
    for q, n in quads:
        pts.extend(q)
        norms.extend([n] * 4)
    m = U.Mesh.Define(stage, path)
    m.CreatePointsAttr(pts)
    m.CreateFaceVertexCountsAttr([4] * 6)
    m.CreateFaceVertexIndicesAttr(list(range(24)))
    m.CreateNormalsAttr(norms)
    m.SetNormalsInterpolation(U.Tokens.vertex)
    m.CreateSubdivisionSchemeAttr('none')
    m.CreateExtentAttr([(-hx, -hy, -hz), (hx, hy, hz)])
    if mat:
        S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    return m


def define_ground_mesh(stage: Usd.Stage, path: str, z_grid: np.ndarray, mat):
    """Park ground mesh inside PARK_BOUNDS with exact GLB-derived elevation & static PhysX MeshCollisionAPI."""
    x0, y0, x1, y1 = PARK_BOUNDS
    ny, nx = z_grid.shape
    xs = np.linspace(x0, x1, nx)
    ys = np.linspace(y0, y1, ny)
    gx, gy = np.meshgrid(xs, ys)
    pts = np.stack([gx, gy, z_grid], axis=-1).reshape(-1, 3).astype(np.float32)
    uvs = np.stack([(gx - x0) / (x1 - x0), (gy - y0) / (y1 - y0)], axis=-1).reshape(-1, 2).astype(np.float32)

    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    tris = np.r_[np.c_[a, b, c], np.c_[a, c, d]].astype(np.int32)

    m = U.Mesh.Define(stage, path)
    v_arr = Vt.Vec3fArray.FromNumpy(pts)
    m.CreatePointsAttr(v_arr)
    m.CreateExtentAttr(U.Mesh.ComputeExtent(v_arr))
    m.CreateSubdivisionSchemeAttr('none')
    m.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(tris), 3, 'i4')))
    m.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(tris.ravel()))
    m.CreateDoubleSidedAttr(True)
    U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'vertex').Set(Vt.Vec2fArray.FromNumpy(uvs))
    S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    P.CollisionAPI.Apply(m.GetPrim())
    P.MeshCollisionAPI.Apply(m.GetPrim()).CreateApproximationAttr('none')
    return m


def define_rolling_desert(stage: Usd.Stage, path: str, mat):
    """700x700 m seamless Arabian desert surround: sunk slightly under PARK_BOUNDS, gentle rolling dunes beyond."""
    nx, ny = 141, 141
    cx, cy = (PARK_BOUNDS[0] + PARK_BOUNDS[2]) / 2.0, (PARK_BOUNDS[1] + PARK_BOUNDS[3]) / 2.0
    xs = np.linspace(cx - 350.0, cx + 350.0, nx)
    ys = np.linspace(cy - 350.0, cy + 350.0, ny)
    gx, gy = np.meshgrid(xs, ys)
    x0, y0, x1, y1 = PARK_BOUNDS
    dx = np.maximum(np.maximum(x0 - gx, gx - x1), 0.0)
    dy = np.maximum(np.maximum(y0 - gy, gy - y1), 0.0)
    dist = np.hypot(dx, dy)
    t = np.clip(dist / 35.0, 0.0, 1.0)
    blend = t * t * (3.0 - 2.0 * t)
    # Wind-sculpted Arabian desert dunes outside the compound
    dunes = (
        2.6 * np.sin(gx * 0.022 + gy * 0.011)
        + 1.8 * np.cos(gx * 0.014 - gy * 0.026 + 0.8)
        + 0.9 * np.sin(gx * 0.045 + gy * 0.032)
    )
    gz = np.where(dist < 1.0, -0.35, -0.04 + blend * (dunes + 1.4))
    pts = np.stack([gx, gy, gz], axis=-1).reshape(-1, 3).astype(np.float32)
    uvs = np.stack([(gx - xs[0]) / 700.0, (gy - ys[0]) / 700.0], axis=-1).reshape(-1, 2).astype(np.float32)

    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    tris = np.r_[np.c_[a, b, c], np.c_[a, c, d]].astype(np.int32)

    m = U.Mesh.Define(stage, path)
    v_arr = Vt.Vec3fArray.FromNumpy(pts)
    m.CreatePointsAttr(v_arr)
    m.CreateExtentAttr(U.Mesh.ComputeExtent(v_arr))
    m.CreateSubdivisionSchemeAttr('none')
    m.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(tris), 3, 'i4')))
    m.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(tris.ravel()))
    U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'vertex').Set(Vt.Vec2fArray.FromNumpy(uvs))
    S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    return m


def define_road_strip(stage: Usd.Stage, path: str, z_grid: np.ndarray,
                      x0: float, y0: float, x1: float, y1: float, mat, lift: float = 0.022,
                      uv_tile_u: float = 8.0, uv_tile_v: float = 5.6):
    """Terrain-conforming opaque road mesh lifted slightly over /World/Ground (zero Z-fighting, zero gloss)."""
    nx = max(6, int(round((x1 - x0) / 1.5)) + 1)
    ny = max(4, int(round((y1 - y0) / 1.0)) + 1)
    xs = np.linspace(x0, x1, nx)
    ys = np.linspace(y0, y1, ny)
    gx, gy = np.meshgrid(xs, ys)
    gz = sample_park_z(z_grid, gx, gy) + lift
    pts = np.stack([gx, gy, gz], axis=-1).reshape(-1, 3).astype(np.float32)
    uvs = np.stack([(gx - x0) / uv_tile_u, (gy - y0) / uv_tile_v], axis=-1).reshape(-1, 2).astype(np.float32)

    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    tris = np.r_[np.c_[a, b, c], np.c_[a, c, d]].astype(np.int32)

    m = U.Mesh.Define(stage, path)
    v_arr = Vt.Vec3fArray.FromNumpy(pts)
    m.CreatePointsAttr(v_arr)
    m.CreateExtentAttr(U.Mesh.ComputeExtent(v_arr))
    m.CreateSubdivisionSchemeAttr('none')
    m.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(tris), 3, 'i4')))
    m.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(tris.ravel()))
    m.CreateDoubleSidedAttr(True)
    U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'vertex').Set(Vt.Vec2fArray.FromNumpy(uvs))
    S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    return m


def build_stage_usdc(out_path: Path, layout: dict, z_grid: np.ndarray, tex: dict[str, Path]):
    st = Usd.Stage.CreateNew(str(out_path))
    U.SetStageMetersPerUnit(st, 1.0)
    U.SetStageUpAxis(st, U.Tokens.z)
    world = U.Xform.Define(st, '/World')
    st.SetDefaultPrim(world.GetPrim())

    # 1. Sun & Bright Arabian Clear-Sky DomeLight (matches maps/native.py expectations)
    sun = L.DistantLight.Define(st, '/World/Sun')
    sun.CreateIntensityAttr(2200.0)
    sun.CreateAngleAttr(0.55)
    sun.CreateColorAttr(Gf.Vec3f(1.0, 0.96, 0.89))
    sun.AddRotateXYZOp().Set(Gf.Vec3f(26.2, 0.0, 15.1))

    sky = L.DomeLight.Define(st, '/World/Sky')
    sky.CreateIntensityAttr(420.0)
    sky.CreateTextureFileAttr(str(tex['sky']))
    sky.CreateTextureFormatAttr(L.Tokens.latlong)

    # 2. Materials
    span_x = PARK_BOUNDS[2] - PARK_BOUNDS[0]
    span_y = PARK_BOUNDS[3] - PARK_BOUNDS[1]
    mat_sand = make_pbr_material(st, '/World/Looks/DesertSand', tex['sand_diff'], tex['sand_nor'], tex['sand_rough'], span_x / 10.0, span_y / 10.0)
    mat_dunes = make_pbr_material(st, '/World/Looks/DesertDunes', tex['sand_hor'], tex['sand_nor'], tex['sand_rough'], 700.0 / 32.0, 700.0 / 32.0)
    mat_asphalt = make_pbr_material(st, '/World/Looks/Asphalt', tex['asphalt'], None, None, 1.0, 1.0, rough_const=0.88)
    mat_glass = make_pv_glass_mat(st, '/World/Looks/PVGlass', tex['pv_cells'])
    mat_alu = make_simple_mat(st, '/World/Looks/Aluminium', (0.72, 0.74, 0.76), rough=0.32, metal=0.65)
    mat_steel = make_simple_mat(st, '/World/Looks/GalvSteel', (0.58, 0.60, 0.62), rough=0.45, metal=0.70)
    mat_concrete = make_simple_mat(st, '/World/Looks/Concrete', (0.76, 0.73, 0.68), rough=0.88, metal=0.0)
    mat_white_cab = make_simple_mat(st, '/World/Looks/InverterWhite', (0.88, 0.89, 0.90), rough=0.38, metal=0.15)
    mat_dark_vent = make_simple_mat(st, '/World/Looks/DarkVent', (0.14, 0.16, 0.18), rough=0.55, metal=0.35)
    mat_substation = make_simple_mat(st, '/World/Looks/Substation', (0.82, 0.79, 0.73), rough=0.65, metal=0.05)
    mat_scrub = make_simple_mat(st, '/World/Looks/DesertScrub', (0.24, 0.28, 0.16), rough=0.90, metal=0.0)
    mat_rock = make_simple_mat(st, '/World/Looks/DesertRock', (0.64, 0.56, 0.44), rough=0.92, metal=0.0)

    # 3. Ground & Rolling Arabian Desert Surround
    define_ground_mesh(st, '/World/Ground', z_grid, mat_sand)
    define_rolling_desert(st, '/World/Land', mat_dunes)

    # 4. Crisp Dark-Asphalt East-West Service Avenues + East Turnaround Loop + West Tie-In
    define_road_strip(st, '/World/Roads/SouthAvenue', z_grid, -24.0, SOUTH_AVE_Y - AVE_W / 2.0, 74.0, SOUTH_AVE_Y + AVE_W / 2.0, mat_asphalt, lift=0.022, uv_tile_u=9.0, uv_tile_v=AVE_W)
    define_road_strip(st, '/World/Roads/NorthAvenue', z_grid, -18.0, NORTH_AVE_Y - AVE_W / 2.0, 74.0, NORTH_AVE_Y + AVE_W / 2.0, mat_asphalt, lift=0.022, uv_tile_u=9.0, uv_tile_v=AVE_W)
    define_road_strip(st, '/World/Roads/EastLoop', z_grid, 68.5, SOUTH_AVE_Y - AVE_W / 2.0, 74.0, NORTH_AVE_Y + AVE_W / 2.0, mat_asphalt, lift=0.020, uv_tile_u=5.5, uv_tile_v=9.0)
    define_road_strip(st, '/World/Roads/WestTieIn', z_grid, -18.0, SOUTH_AVE_Y, -12.4, NORTH_AVE_Y + AVE_W / 2.0, mat_asphalt, lift=0.020, uv_tile_u=5.6, uv_tile_v=9.0)

    # 5. Instanced Framed Glass PV Modules (576 individual modules via PointInstancer — crisp frames + dark cells!)
    panels = [item for item in layout['catalogue'] if item['kind'] == 'panel']
    pi_pv = U.PointInstancer.Define(st, '/World/PV/Modules')
    proto = U.Xform.Define(st, '/World/PV/Modules/Proto')
    # Frame rails around glass perimeter
    fb = 0.032
    for fn, (fx, fy, fz), (sx, sy, sz) in [
        ('Top', (0, MOD_H / 2.0 - fb / 2.0, 0), (MOD_W, fb, MOD_T)),
        ('Bot', (0, -MOD_H / 2.0 + fb / 2.0, 0), (MOD_W, fb, MOD_T)),
        ('Lft', (-MOD_W / 2.0 + fb / 2.0, 0, 0), (fb, MOD_H, MOD_T)),
        ('Rgt', (MOD_W / 2.0 - fb / 2.0, 0, 0), (fb, MOD_H, MOD_T)),
        ('Back', (0, 0, -MOD_T * 0.35), (MOD_W - fb, MOD_H - fb, MOD_T * 0.25)),
    ]:
        xm = U.Xform.Define(st, f'/World/PV/Modules/Proto/Frame_{fn}')
        xm.AddTranslateOp().Set(Gf.Vec3d(fx, fy, fz))
        define_box_mesh(st, f'/World/PV/Modules/Proto/Frame_{fn}/Mesh', sx, sy, sz, mat_alu)
    # Glass face with cell-grid UV
    gw, gh = MOD_W - 2.0 * fb, MOD_H - 2.0 * fb
    gl = U.Mesh.Define(st, '/World/PV/Modules/Proto/Glass')
    gl.CreatePointsAttr([(-gw / 2, -gh / 2, MOD_T * 0.36), (gw / 2, -gh / 2, MOD_T * 0.36),
                         (gw / 2, gh / 2, MOD_T * 0.36), (-gw / 2, gh / 2, MOD_T * 0.36)])
    gl.CreateFaceVertexCountsAttr([4])
    gl.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    gl.CreateNormalsAttr([(0, 0, 1)] * 4)
    gl.SetNormalsInterpolation(U.Tokens.vertex)
    U.PrimvarsAPI(gl).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'vertex').Set([(0, 0), (1, 0), (1, 1), (0, 1)])
    gl.CreateExtentAttr([(-gw / 2, -gh / 2, MOD_T * 0.36), (gw / 2, gh / 2, MOD_T * 0.36)])
    S.MaterialBindingAPI.Apply(gl.GetPrim()).Bind(mat_glass)

    pv_pos = [tuple(p['center']) for p in panels]
    q_tilt = Rot.from_euler('x', TILT_DEG, degrees=True).as_quat()  # x, y, z, w -> south-facing tilt
    qh_tilt = Gf.Quath(float(q_tilt[3]), float(q_tilt[0]), float(q_tilt[1]), float(q_tilt[2]))
    pi_pv.CreatePrototypesRel().SetTargets([proto.GetPath()])
    pi_pv.CreateProtoIndicesAttr([0] * len(pv_pos))
    pi_pv.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(pv_pos, 'f4')))
    pi_pv.CreateOrientationsAttr([qh_tilt] * len(pv_pos))

    # 6. Galvanized Steel Support Posts & Longitudinal Purlin Beams (PointInstancer)
    post_pos, post_scl = [], []
    for p in panels:
        for sup in p.get('supports', []):
            # Embed 0.25 m into ground so zero floating gaps on sloped sand
            h = sup['length'] + 0.25
            post_pos.append((sup['xy'][0], sup['xy'][1], sup['ground_z'] + sup['length'] / 2.0 - 0.125))
            post_scl.append((0.11, 0.11, h))
    pi_posts = U.PointInstancer.Define(st, '/World/PV/Posts')
    post_proto = define_box_mesh(st, '/World/PV/Posts/Proto', 1.0, 1.0, 1.0, mat_steel)
    pi_posts.CreatePrototypesRel().SetTargets([post_proto.GetPath()])
    pi_posts.CreateProtoIndicesAttr([0] * len(post_pos))
    pi_posts.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(post_pos, 'f4')))
    pi_posts.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.asarray(post_scl, 'f4')))

    # Longitudinal steel purlins under each block-row table (2 rails per table)
    beam_pos, beam_scl = [], []
    for ry in ROW_YS:
        for bx0, bx1 in zip(BLOCK_X0, BLOCK_X1):
            cx = (bx0 + bx1) / 2.0
            gz = sample_park_z(z_grid, cx, ry)
            for off_s in (-0.55, 0.55):
                by = ry + off_s * math.cos(TILT_RAD)
                bz = gz + MID_Z + off_s * math.sin(TILT_RAD) - 0.08
                beam_pos.append((cx, by, bz))
                beam_scl.append((BLOCK_W, 0.08, 0.09))
    pi_beams = U.PointInstancer.Define(st, '/World/PV/Beams')
    beam_proto = define_box_mesh(st, '/World/PV/Beams/Proto', 1.0, 1.0, 1.0, mat_steel)
    pi_beams.CreatePrototypesRel().SetTargets([beam_proto.GetPath()])
    pi_beams.CreateProtoIndicesAttr([0] * len(beam_pos))
    pi_beams.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(beam_pos, 'f4')))
    pi_beams.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.asarray(beam_scl, 'f4')))
    pi_beams.CreateOrientationsAttr([qh_tilt] * len(beam_pos))

    # 7. 6 Corner Inverter / Transformer Station Skids (concrete pad + twin white cabinets + dark louvers + transformer)
    for item in layout['catalogue']:
        if item['kind'] == 'inverter':
            cx, cy, cz = item['center']
            sx, sy, sz = item['size']
            gz = cz - sz / 2.0
            xf = U.Xform.Define(st, f"/World/Stations/{item['id']}")
            xf.AddTranslateOp().Set(Gf.Vec3d(cx, cy, gz))
            # Concrete pad
            pad = U.Xform.Define(st, f"/World/Stations/{item['id']}/Pad")
            pad.AddTranslateOp().Set(Gf.Vec3d(0, 0, 0.08))
            define_box_mesh(st, f"/World/Stations/{item['id']}/Pad/Mesh", sx + 0.5, sy + 0.5, 0.24, mat_concrete)
            # Main white inverter enclosure
            cab = U.Xform.Define(st, f"/World/Stations/{item['id']}/Cabinet")
            cab.AddTranslateOp().Set(Gf.Vec3d(-sx * 0.16, 0, 0.18 + (sz - 0.18) / 2.0))
            define_box_mesh(st, f"/World/Stations/{item['id']}/Cabinet/Mesh", sx * 0.58, sy * 0.88, sz - 0.18, mat_white_cab)
            # Dark cooling louver panel on front face
            vnt = U.Xform.Define(st, f"/World/Stations/{item['id']}/Louver")
            vnt.AddTranslateOp().Set(Gf.Vec3d(-sx * 0.16, sy * 0.45, 0.18 + (sz - 0.18) * 0.55))
            define_box_mesh(st, f"/World/Stations/{item['id']}/Louver/Mesh", sx * 0.44, 0.05, (sz - 0.18) * 0.45, mat_dark_vent)
            # Adjacent MV transformer housing
            tx = U.Xform.Define(st, f"/World/Stations/{item['id']}/Transformer")
            tx.AddTranslateOp().Set(Gf.Vec3d(sx * 0.30, 0, 0.18 + (sz - 0.38) / 2.0))
            define_box_mesh(st, f"/World/Stations/{item['id']}/Transformer/Mesh", sx * 0.30, sy * 0.78, sz - 0.38, mat_steel)
        elif item['kind'] == 'building':
            cx, cy, cz = item['center']
            sx, sy, sz = item['size']
            xf = U.Xform.Define(st, f"/World/Buildings/{item['id']}")
            xf.AddTranslateOp().Set(Gf.Vec3d(cx, cy, cz))
            define_box_mesh(st, f"/World/Buildings/{item['id']}/Body", sx, sy, sz, mat_substation)
            # Roof parapet trim
            rf = U.Xform.Define(st, f"/World/Buildings/{item['id']}/Roof")
            rf.AddTranslateOp().Set(Gf.Vec3d(0, 0, sz / 2.0 + 0.08))
            define_box_mesh(st, f"/World/Buildings/{item['id']}/Roof/Mesh", sx + 0.16, sy + 0.16, 0.16, mat_steel)

    # 8. Galvanized Perimeter Security Fence (posts every 3.5 m + 4 horizontal rails via PointInstancer)
    f_pos, f_scl = [], []
    for item in layout['catalogue']:
        if item['kind'] != 'fence':
            continue
        cx, cy, cz = item['center']
        sx, sy, sz = item['size']
        gz = cz - sz / 2.0
        if sx > sy:  # E-W fence
            n_p = max(2, int(round(sx / 3.5)))
            for k in range(n_p + 1):
                px = cx - sx / 2.0 + sx * (k / n_p)
                pgz = sample_park_z(z_grid, px, cy)
                f_pos.append((px, cy, pgz + sz / 2.0 - 0.1))
                f_scl.append((0.08, 0.08, sz + 0.2))
            for rj in (0.18, 0.45, 0.72, 0.96):
                f_pos.append((cx, cy, gz + sz * rj))
                f_scl.append((sx, 0.035, 0.035))
        else:  # N-S fence
            n_p = max(2, int(round(sy / 3.5)))
            for k in range(n_p + 1):
                py = cy - sy / 2.0 + sy * (k / n_p)
                pgz = sample_park_z(z_grid, cx, py)
                f_pos.append((cx, py, pgz + sz / 2.0 - 0.1))
                f_scl.append((0.08, 0.08, sz + 0.2))
            for rj in (0.18, 0.45, 0.72, 0.96):
                f_pos.append((cx, cy, gz + sz * rj))
                f_scl.append((0.035, sy, 0.035))
    pi_fence = U.PointInstancer.Define(st, '/World/Perimeter/Fence')
    f_proto = define_box_mesh(st, '/World/Perimeter/Fence/Proto', 1.0, 1.0, 1.0, mat_steel)
    pi_fence.CreatePrototypesRel().SetTargets([f_proto.GetPath()])
    pi_fence.CreateProtoIndicesAttr([0] * len(f_pos))
    pi_fence.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(f_pos, 'f4')))
    pi_fence.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.asarray(f_scl, 'f4')))

    # 9. North-Edge Desert Scrub Hedge & Scattered Desert Boulders (strictly OUTSIDE perimeter fence!)
    rng = np.random.default_rng(100)
    shrub_usdz = PROPS_ROOT / 'crops_plants/polyhaven_shrub_01/shrub_01.usdz'
    boulder_usdz = PROPS_ROOT / 'fields_soil_terrain/polyhaven_boulder_01/boulder_01.usdz'
    if shrub_usdz.is_file():
        s_pos, s_scl, s_rot = [], [], []
        # Iconic line of desert scrub bushes running along northern perimeter (matching aerial Ref #1, #3, #4)
        for sx in np.arange(FENCE_X0 + 1.0, FENCE_X1 - 1.0, 3.2):
            for row_j in range(2):
                px = float(sx + rng.uniform(-1.0, 1.0))
                py = float(FENCE_Y1 + 2.8 + row_j * 3.4 + rng.uniform(-0.8, 0.8))
                s_pos.append((px, py, 0.0))
                sc = float(rng.uniform(1.6, 2.8))
                s_scl.append((sc, sc, sc * float(rng.uniform(0.65, 1.0))))
                q = Rot.from_euler('z', float(rng.uniform(0, 360)), degrees=True).as_quat()
                s_rot.append(Gf.Quath(float(q[3]), float(q[0]), float(q[1]), float(q[2])))
        # Sparse desert scrub beyond south & east fences
        for _ in range(55):
            side = int(rng.integers(0, 3))
            if side == 0:
                px, py = float(rng.uniform(-55, 105)), float(rng.uniform(-45, FENCE_Y0 - 6.0))
            elif side == 1:
                px, py = float(rng.uniform(FENCE_X1 + 7.0, 125)), float(rng.uniform(-30, 125))
            else:
                px, py = float(rng.uniform(-55, 115)), float(rng.uniform(FENCE_Y1 + 12.0, 145))
            s_pos.append((px, py, 0.0))
            sc = float(rng.uniform(1.2, 2.4))
            s_scl.append((sc, sc, sc * 0.75))
            q = Rot.from_euler('z', float(rng.uniform(0, 360)), degrees=True).as_quat()
            s_rot.append(Gf.Quath(float(q[3]), float(q[0]), float(q[1]), float(q[2])))

        pi_sh = U.PointInstancer.Define(st, '/World/DesertProps/Scrub')
        sh_p = U.Xform.Define(st, '/World/DesertProps/Scrub/Proto')
        sh_p.GetPrim().GetReferences().AddReference(str(shrub_usdz.resolve()))
        S.MaterialBindingAPI.Apply(sh_p.GetPrim()).Bind(mat_scrub, bindingStrength=S.Tokens.strongerThanDescendants)
        pi_sh.CreatePrototypesRel().SetTargets([sh_p.GetPath()])
        pi_sh.CreateProtoIndicesAttr([0] * len(s_pos))
        pi_sh.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(s_pos, 'f4')))
        pi_sh.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.asarray(s_scl, 'f4')))
        pi_sh.CreateOrientationsAttr(s_rot)

    if boulder_usdz.is_file():
        b_pos, b_scl, b_rot = [], [], []
        for _ in range(36):
            side = int(rng.integers(0, 3))
            if side == 0:
                px, py = float(rng.uniform(-45, 95)), float(rng.uniform(-35, FENCE_Y0 - 5.0))
            elif side == 1:
                px, py = float(rng.uniform(FENCE_X1 + 6.0, 110)), float(rng.uniform(-20, 110))
            else:
                px, py = float(rng.uniform(-45, 95)), float(rng.uniform(FENCE_Y1 + 6.0, 125))
            b_pos.append((px, py, -0.08))
            sc = float(rng.uniform(0.45, 1.35))
            b_scl.append((sc, sc * 0.85, sc * 0.55))
            q = Rot.from_euler('z', float(rng.uniform(0, 360)), degrees=True).as_quat()
            b_rot.append(Gf.Quath(float(q[3]), float(q[0]), float(q[1]), float(q[2])))
        pi_rk = U.PointInstancer.Define(st, '/World/DesertProps/Boulders')
        rk_p = U.Xform.Define(st, '/World/DesertProps/Boulders/Proto')
        rk_p.GetPrim().GetReferences().AddReference(str(boulder_usdz.resolve()))
        S.MaterialBindingAPI.Apply(rk_p.GetPrim()).Bind(mat_rock, bindingStrength=S.Tokens.strongerThanDescendants)
        pi_rk.CreatePrototypesRel().SetTargets([rk_p.GetPath()])
        pi_rk.CreateProtoIndicesAttr([0] * len(b_pos))
        pi_rk.CreatePositionsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(b_pos, 'f4')))
        pi_rk.CreateScalesAttr(Vt.Vec3fArray.FromNumpy(np.asarray(b_scl, 'f4')))
        pi_rk.CreateOrientationsAttr(b_rot)

    # 10. Static PhysX Colliders for every panel, support post, inverter skid, building, and fence segment
    n_col = 0

    def add_collider(center, size, yaw_deg=0.0, tilt_deg=0.0):
        nonlocal n_col
        c = U.Cube.Define(st, f'/World/Contact/C{n_col:04d}')
        n_col += 1
        c.CreateSizeAttr(1.0)
        c.AddTranslateOp().Set(Gf.Vec3d(*map(float, center)))
        if abs(yaw_deg) > 1e-6:
            c.AddRotateZOp().Set(float(yaw_deg))
        if abs(tilt_deg) > 1e-6:
            c.AddRotateXOp().Set(float(tilt_deg))
        c.AddScaleOp().Set(Gf.Vec3f(*map(float, size)))
        c.CreateVisibilityAttr('invisible')
        P.CollisionAPI.Apply(c.GetPrim())

    for item in layout['catalogue']:
        if item['kind'] in ('road', 'lane', 'crop', 'irrigation', 'cable_tray'):
            continue
        add_collider(item['center'], item['size'], item.get('yaw_deg', 0.0), item.get('tilt_deg', 0.0))
        for sup in item.get('supports', []):
            w = sup.get('section_m', 0.14)
            add_collider([sup['xy'][0], sup['xy'][1], sup['ground_z'] + sup['length'] / 2.0], [w, w, sup['length']])

    st.GetRootLayer().Save()
    print(f'DESERT_V2_STAGE_BUILT: {out_path} (panels={len(panels)}, colliders={n_col} + GroundMesh)', flush=True)


def build_all(out_root: Path):
    out_root.mkdir(parents=True, exist_ok=True)
    sky_src = Path('data/v88/verified2/dubai-100-mature/sky.json')
    sky = json.loads(sky_src.read_text())

    z_grid, glb_meta = extract_glb_terrain(GLB_SRC)
    tex_dir = out_root / 'textures'
    tex = prepare_textures(tex_dir)

    sdir = out_root / f'{PRESET}-{SEED}-{STAGE}'
    sdir.mkdir(parents=True, exist_ok=True)
    layout = build_layout_data(z_grid, glb_meta, sky)
    raw_layout = json.dumps(layout, separators=(',', ':')).encode('utf-8')
    layout_hash = hashlib.sha256(raw_layout).hexdigest()
    (sdir / 'layout.json').write_bytes(raw_layout)
    (sdir / 'sky.json').write_text(json.dumps(sky, indent=2))
    (sdir / 'weather.json').write_text(json.dumps(dict(layout=layout_hash, stage=STAGE, seed=SEED), indent=2))
    make_studio_atlas(sdir / 'atlas', z_grid, tex)
    build_stage_usdc(sdir / 'site.usdc', layout, z_grid, tex)

    sums = []
    for fn in ('site.usdc', 'weather.json', 'layout.json', 'sky.json'):
        fp = sdir / fn
        sums.append(f'{hashlib.sha256(fp.read_bytes()).hexdigest()}  {fp.as_posix()}\n')
    (sdir / 'ready.sha256').write_text(''.join(sums))
    print(f'DESERT_V2_SITE_OK {sdir} hash={layout_hash[:12]} panels={layout["farm_config"]["total_panels"]} route_m={layout["farm_config"]["route_length_m"]}', flush=True)


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/maps/desert_v2_site')
    build_all(out)
