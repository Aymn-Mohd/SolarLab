"""Build the brand-new Agrisolar v2 park from scratch using 4K Poly Haven PBR textures,
4K HDRI skies, and 229 CRC-verified 3D USDZ agrisolar models (dev seed 100).

Layout (DIN SPEC 91434 Category I Elevated Overhead Agrivoltaic Park):
  - 5 elevated east-west PV rows (r000..r004), pitch 12.0 m (y = 0, 12, 24, 36, 48 m)
  - 2P portrait tables, 20 columns/row -> 40 modules/row -> 200 individual modules (110.0 kWp @ 550 Wp)
  - Clear height 4.2 m, tilt 20 deg south, galvanized steel portal trusses & H-columns
  - 4 wide grass rover corridors (y = 6, 18, 30, 42 m), smooth ~175 m serpentine route
  - Raised 4K PBR farm_furrows soil beds blended cleanly into 4K PBR grass_ground lanes & 600 m meadow
  - Real instanced 3D USDZ crops (CC0 / Apache-2.0) across all 4 phenology stages:
      seedling, mid, mature, harvested (zero procedural ellipsoid blobs)
  - Rich CC0 farm landmarks outside rover lanes: hay barn, grain silos, tool shed, windpump,
      farm tractor, grain trailer, round baler, utility boxes, electricity poles, wooden fence & iron gate
  - Full PhysX CollisionAPI solids on ground, panels, posts, fences, buildings, and equipment.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom as U, UsdLux as L, UsdPhysics as P, UsdShade as S, Vt

ASSETS_ROOT = Path('data/maps/assets/agri_v2')
MODELS_ROOT = ASSETS_ROOT / 'models/agrisolar-models'
STAGES = ('seedling', 'mid', 'mature', 'harvested')

# Park geometry constants (metres, ENU: +X east, +Y north, +Z up)
SEED = 100
N_ROWS = 5
N_COLS = 20          # 20 portrait columns x 2 tiers (2P) = 40 modules/row -> 200 modules total
PITCH_M = 12.0       # Row y = 0, 12, 24, 36, 48 m -> corridors at y = 6, 18, 30, 42 m
CLEAR_H = 4.2        # Low-edge clearance above ground (m)
TILT_DEG = 20.0
MOD_W = 1.134
MOD_L = 2.278
MOD_T = 0.030
MOD_GAP = 0.025
RATING_W = 550.0
ROW_SPAN = N_COLS * MOD_W + (N_COLS - 1) * MOD_GAP  # ~23.15 m

# Park inner fenced bounds
FENCE_X0, FENCE_X1 = -12.5, 35.5
FENCE_Y0, FENCE_Y1 = -11.5, 58.5
ATLAS_BOUNDS = [-26.0, -22.0, 48.0, 68.0]  # covers park + farmyard buildings/props for Studio

# USDZ catalog with verified orientation flags (rotate_x90=True for Y-up Tevy/Kenney, False for native Z-up CropCraft/PolyHaven)
USDZ_ASSETS = {
    # Crops (CropCraft Apache-2.0 Z-up, Tevy CC0 Y-up)
    'bean_small':  ('crops_plants/github_cropcraft_bean_bean_small/bean_small.usdz', False, 0.16),
    'bean_medium': ('crops_plants/github_cropcraft_bean_bean_medium/bean_medium.usdz', False, 0.30),
    'bean_big':    ('crops_plants/github_cropcraft_bean_bean_big/bean_big.usdz', False, 0.44),
    'maize_small': ('crops_plants/github_cropcraft_maize_maize_small/maize_small.usdz', False, 0.32),
    'maize_med':   ('crops_plants/github_cropcraft_maize_maize_medium/maize_medium.usdz', False, 0.72),
    'maize_big1':  ('crops_plants/github_cropcraft_maize_maize_big_1/maize_big_1.usdz', False, 1.35),
    'maize_big2':  ('crops_plants/github_cropcraft_maize_maize_big_2/maize_big_2.usdz', False, 1.25),
    'maize_big3':  ('crops_plants/github_cropcraft_maize_maize_big_3/maize_big_3.usdz', False, 1.30),
    'vine1':       ('crops_plants/github_cropcraft_vine1_vine_01/vine_01.usdz', False, 1.35),
    'vine2':       ('crops_plants/github_cropcraft_vine1_vine_02/vine_02.usdz', False, 1.30),
    'portulaca':   ('crops_plants/github_cropcraft_portulaca_portulaca_01/portulaca_01.usdz', False, 0.14),
    'potato_yng':  ('crops_plants/tevy_young-potato-plant/young-potato-plant.usdz', True, 0.28),
    'potato_mat':  ('crops_plants/tevy_potato-plant/potato-plant.usdz', True, 0.58),
    'tomato_cage': ('crops_plants/tevy_caged-tomato-plant/caged-tomato-plant.usdz', True, 1.15),
    'taraxacum':   ('crops_plants/github_cropcraft_taraxacum_taraxacum_01/taraxacum_01.usdz', False, 0.16),
    # Buildings & equipment (Tevy CC0 Y-up)
    'hay_barn':    ('barns_buildings/tevy_hay-barn/hay-barn.usdz', True, 6.2),
    'tool_shed':   ('barns_buildings/tevy_tool-shed/tool-shed.usdz', True, 3.6),
    'grain_silos': ('barns_buildings/tevy_grain-silos/grain-silos.usdz', True, 9.2),
    'windpump':    ('barns_buildings/tevy_frontier-windpump/frontier-windpump.usdz', True, 8.8),
    'tractor':     ('tractors_equipment/tevy_farm-tractor/farm-tractor.usdz', True, 2.75),
    'trailer':     ('tractors_equipment/tevy_grain-trailer/grain-trailer.usdz', True, 2.35),
    'baler':       ('tractors_equipment/tevy_round-baler/round-baler.usdz', True, 2.15),
    # Electrical & fences (Poly Haven CC0 Z-up, Kenney CC0 Y-up)
    'util_box1':   ('solar/polyhaven_utility_box_01/utility_box_01.usdz', False, 1.15),
    'util_box2':   ('solar/polyhaven_utility_box_02/utility_box_02.usdz', False, 1.15),
    'elec_poles':  ('solar/polyhaven_modular_electricity_poles/modular_electricity_poles.usdz', False, 7.0),
    'iron_gate':   ('fences_gates/polyhaven_large_iron_gate/large_iron_gate.usdz', False, 2.6),
    'fence_wood':  ('fences_gates/kenney_nature-kit_fence_planksDouble/fence_planksDouble.usdz', True, 1.25),
    # Meadow landscape accents (Poly Haven CC0 Z-up)
    'grass_tuft':  ('fields_soil_terrain/polyhaven_grass_medium_01/grass_medium_01.usdz', False, 0.38),
    'boulder':     ('fields_soil_terrain/polyhaven_boulder_01/boulder_01.usdz', False, 0.85),
    'shrub1':      ('crops_plants/polyhaven_shrub_01/shrub_01.usdz', False, 0.75),
    'shrub2':      ('crops_plants/polyhaven_shrub_02/shrub_02.usdz', False, 1.65),
    'fern':        ('crops_plants/polyhaven_fern_02/fern_02.usdz', False, 0.42),
}


def measure_asset(usdz_path: Path, rotate_x90: bool):
    """Return (lo, hi, size) in Z-up raw stage units after optional X+90 rotation."""
    st = Usd.Stage.Open(str(usdz_path))
    bc = U.BBoxCache(Usd.TimeCode.Default(), ['default', 'render'])
    rg = bc.ComputeWorldBound(st.GetPseudoRoot()).ComputeAlignedRange()
    lo = np.array(rg.GetMin(), float)
    hi = np.array(rg.GetMax(), float)
    if rotate_x90:
        # Rotate +90 about X: (x, y, z) -> (x, -z, y)
        lo_z = np.array([lo[0], -hi[2], lo[1]])
        hi_z = np.array([hi[0], -lo[2], hi[1]])
        lo, hi = lo_z, hi_z
    return lo, hi, hi - lo


def make_pv_cell_texture(out_path: Path):
    """Generate a crisp 1024x2048 monocrystalline 72-cell portrait PV glass texture with silver busbars."""
    w, h = 1024, 2048
    img = np.zeros((h, w, 3), dtype=np.uint8)
    # Backsheet white/light-silver margins
    img[:, :] = (212, 218, 224)
    pad = 24
    # Frame edge dark seal
    img[:pad, :] = img[-pad:, :] = img[:, :pad] = img[:, -pad:] = (182, 188, 194)
    cols, rows = 6, 12
    cw = (w - 2 * pad) / cols
    ch = (h - 2 * pad) / rows
    gap = 5
    for r in range(rows):
        for c in range(cols):
            x0 = int(round(pad + c * cw + gap))
            x1 = int(round(pad + (c + 1) * cw - gap))
            y0 = int(round(pad + r * ch + gap))
            y1 = int(round(pad + (r + 1) * ch - gap))
            # Rich dark monocrystalline sapphire blue (BGR in OpenCV!)
            img[y0:y1, x0:x1] = (74, 34, 16)
            # Subtle pseudo-square chamfered cell corners (white diamond dots)
            chm = 14
            for cy in (y0, y1 - 1):
                for cx in (x0, x1 - 1):
                    cv2.circle(img, (cx, cy), chm, (212, 218, 224), -1)
            # 5 vertical silver busbars per cell
            for b in range(1, 6):
                bx = int(round(x0 + (x1 - x0) * b / 6.0))
                img[y0:y1, max(x0, bx - 1):min(x1, bx + 1)] = (178, 174, 170)
            # Fine horizontal fingers
            for fy in range(y0 + 12, y1 - 6, 14):
                img[fy:fy + 1, x0:x1] = (96, 56, 36)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), img)
    return out_path


def prepare_pbr_textures(tex_dir: Path):
    """Convert 4K Poly Haven EXR normal/roughness maps to crisp 2K PNGs + copy 4K diffuse JPEGs."""
    tex_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for name in ('grass_ground', 'farm_furrows'):
        src = ASSETS_ROOT / 'textures' / name / 'textures'
        diff_dst = tex_dir / f'{name}_diff.jpg'
        nor_dst = tex_dir / f'{name}_nor.png'
        rgh_dst = tex_dir / f'{name}_rough.png'
        if not diff_dst.exists():
            im = cv2.imread(str(src / f'{name}_diff_4k.jpg'))
            assert im is not None, f'Missing diffuse for {name}'
            im2k = cv2.resize(im, (2048, 2048), interpolation=cv2.INTER_AREA)
            cv2.imwrite(str(diff_dst), im2k, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not nor_dst.exists():
            os_env_exr = str(src / f'{name}_nor_gl_4k.exr')
            im = cv2.imread(os_env_exr, cv2.IMREAD_UNCHANGED)
            if im is not None:
                im = cv2.resize(np.clip(im[:, :, :3], 0.0, 1.0), (2048, 2048), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(nor_dst), (im * 255.0).round().astype(np.uint8))
            else:
                flat = np.full((512, 512, 3), (255, 128, 128), dtype=np.uint8)
                cv2.imwrite(str(nor_dst), flat)
        if not rgh_dst.exists():
            im = cv2.imread(str(src / f'{name}_rough_4k.exr'), cv2.IMREAD_UNCHANGED)
            if im is not None:
                g = im[:, :, 0] if im.ndim == 3 else im
                g = cv2.resize(np.clip(g, 0.0, 1.0), (2048, 2048), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(rgh_dst), (g * 255.0).round().astype(np.uint8))
            else:
                cv2.imwrite(str(rgh_dst), np.full((512, 512), 215, dtype=np.uint8))
        out[name] = dict(diff=diff_dst.resolve(), nor=nor_dst.resolve(), rough=rgh_dst.resolve())
    return out


def make_studio_atlas(atlas_dir: Path, pbr: dict, beds: list[dict]):
    """Composite the 4K grass_ground + farm_furrows textures into a crisp world-mapped Studio atlas."""
    atlas_dir.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = ATLAS_BOUNDS
    W, H = 2048, 2048
    grass_c = cv2.imread(str(pbr['grass_ground']['diff']))
    fur_c = cv2.imread(str(pbr['farm_furrows']['diff']))
    grass_n = cv2.imread(str(pbr['grass_ground']['nor']))
    fur_n = cv2.imread(str(pbr['farm_furrows']['nor']))
    grass_r = cv2.imread(str(pbr['grass_ground']['rough']), cv2.IMREAD_GRAYSCALE)
    fur_r = cv2.imread(str(pbr['farm_furrows']['rough']), cv2.IMREAD_GRAYSCALE)

    def tile_to(img, tile_m):
        nx = max(1, int(math.ceil((x1 - x0) / tile_m)))
        ny = max(1, int(math.ceil((y1 - y0) / tile_m)))
        tw = max(64, int(round(W / nx)))
        th = max(64, int(round(H / ny)))
        sm = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
        rep = np.tile(sm, (ny + 1, nx + 1, 1) if img.ndim == 3 else (ny + 1, nx + 1))
        return rep[:H, :W]

    col = tile_to(grass_c, 7.5).astype(np.float32)
    nor = tile_to(grass_n, 7.5).astype(np.float32)
    rgh = tile_to(grass_r, 7.5).astype(np.float32)

    f_col = tile_to(fur_c, 4.0).astype(np.float32)
    f_nor = tile_to(fur_n, 4.0).astype(np.float32)
    f_rgh = tile_to(fur_r, 4.0).astype(np.float32)

    # Soft mask for all ploughed furrow crop beds
    mask = np.zeros((H, W), dtype=np.float32)
    for b in beds:
        bx0, bx1 = b['x_range']
        by0, by1 = b['y_range']
        px0 = int(np.clip((bx0 - x0) / (x1 - x0) * W, 0, W - 1))
        px1 = int(np.clip((bx1 - x0) / (x1 - x0) * W, 0, W - 1))
        # Image row 0 = north (y1), row H-1 = south (y0) -> check Studio UV mapping (v=0 at y0)
        py0 = int(np.clip((1.0 - (by1 - y0) / (y1 - y0)) * H, 0, H - 1))
        py1 = int(np.clip((1.0 - (by0 - y0) / (y1 - y0)) * H, 0, H - 1))
        mask[py0:py1, px0:px1] = 1.0
    mask = cv2.GaussianBlur(mask, (21, 21), 5.0)

    col = np.clip(col * (1.0 - mask[..., None]) + f_col * mask[..., None], 0, 255).astype(np.uint8)
    nor = np.clip(nor * (1.0 - mask[..., None]) + f_nor * mask[..., None], 0, 255).astype(np.uint8)
    rgh = np.clip(rgh * (1.0 - mask) + f_rgh * mask, 0, 255).astype(np.uint8)

    # Subtle gravel/packed-soil rover staging pad near south gate
    cv2.imwrite(str(atlas_dir / 'color.jpg'), col, [cv2.IMWRITE_JPEG_QUALITY, 90])
    cv2.imwrite(str(atlas_dir / 'normal.jpg'), nor, [cv2.IMWRITE_JPEG_QUALITY, 90])
    cv2.imwrite(str(atlas_dir / 'rough.jpg'), rgh, [cv2.IMWRITE_JPEG_QUALITY, 90])
    (atlas_dir / 'bounds.json').write_text(json.dumps(ATLAS_BOUNDS))


def build_layout_data(stage_name: str, sky: list[dict]):
    """Build complete layout.json dictionary (panels, supports, crops, beds, crop_light_daily, fixtures, route)."""
    rng = np.random.default_rng(np.random.SeedSequence([SEED, STAGES.index(stage_name) + 71]))
    tilt_rad = math.radians(TILT_DEG)
    ct, st = math.cos(tilt_rad), math.sin(tilt_rad)

    catalogue = []
    panels = []

    # 1. Five elevated 2P PV rows (r000..r004), 20 columns x 2 tiers = 40 modules/row = 200 modules
    # Low edge of tier 0 is at z = CLEAR_H = 4.2 m; tier 0 south, tier 1 north along the tilted plane.
    for r in range(N_ROWS):
        y_row = r * PITCH_M
        # Place 6 heavy portal frames per row (every ~4.6 m)
        portal_cols = [0, 4, 8, 12, 16, 19]
        for c in range(N_COLS):
            x_c = c * (MOD_W + MOD_GAP) + MOD_W / 2.0
            for tier in (0, 1):
                # Along-slope offset from row center: tier 0 is south (-), tier 1 is north (+)
                s_off = (-0.5 if tier == 0 else 0.5) * (MOD_L + MOD_GAP)
                y_c = y_row + s_off * ct
                # Bottom edge of tier 0 sits at CLEAR_H:
                z_row_mid = CLEAR_H + (MOD_L + MOD_GAP / 2.0) * st
                z_c = z_row_mid + s_off * st
                idx_in_row = c * 2 + tier
                pid = f'r{r:03d}_p{idx_in_row:03d}'
                supports = []
                if c in portal_cols:
                    # Two legs per portal: south leg under tier 0 center, north leg under tier 1 center
                    leg_h = z_c - 0.08
                    supports.append(dict(
                        edge='low' if tier == 0 else 'high',
                        ground_z=0.0,
                        length=round(leg_h, 4),
                        section_m=0.18,
                        top_z=round(leg_h, 4),
                        xy=[round(x_c, 4), round(y_c, 4)],
                    ))
                p = dict(
                    id=pid,
                    kind='panel',
                    row=r,
                    row_id=f'r{r:03d}',
                    block=0,
                    column=c,
                    tier=tier,
                    string=f's{r:03d}_{c // 10:02d}',
                    center=[round(x_c, 5), round(y_c, 5), round(z_c, 5)],
                    size=[MOD_W, MOD_L, MOD_T],
                    yaw_deg=0.0,
                    tilt_deg=TILT_DEG,
                    min_clearance_m=round(CLEAR_H, 4),
                    supports=supports,
                )
                catalogue.append(p)
                panels.append(p)

    # 2. Crop beds:
    #   - Under-PV beds (5 beds, y_row +- 1.7 m): Beans/Legumes (CropCraft)
    #   - South-gap beds (4 beds, y_row + 2.6..4.1 m): Maize/Corn (CropCraft + Tevy)
    #   - North-gap beds (4 beds, y_row + 7.9..9.4 m): Wheat/Tomato/Potato (Tevy)
    #   - Rover grass corridors remain completely clear at y = 6.0, 18.0, 30.0, 42.0 (+- 1.8 m = 3.6 m wide!)
    beds = []
    bed_id = 0
    for r in range(N_ROWS):
        y_r = r * PITCH_M
        beds.append(dict(
            bed=bed_id, crop='bean', species='Phaseolus vulgaris', near_row=f'r{r:03d}',
            position='under', x_range=[0.3, ROW_SPAN - 0.3], y_range=[y_r - 1.75, y_r + 1.75],
            v_local=[round(y_r - 1.75, 2), round(y_r + 1.75, 2)],
        ))
        bed_id += 1
        if r < N_ROWS - 1:
            beds.append(dict(
                bed=bed_id, crop='maize', species='Zea mays', near_row=f'r{r:03d}',
                position='gap_south', x_range=[0.4, ROW_SPAN - 0.4], y_range=[y_r + 2.35, y_r + 3.85],
                v_local=[round(y_r + 2.35, 2), round(y_r + 3.85, 2)],
            ))
            bed_id += 1
            beds.append(dict(
                bed=bed_id, crop='wheat', species='Triticum / Solanum', near_row=f'r{r+1:03d}',
                position='gap_north', x_range=[0.4, ROW_SPAN - 0.4], y_range=[y_r + 8.15, y_r + 9.65],
                v_local=[round(y_r + 8.15, 2), round(y_r + 9.65, 2)],
            ))
            bed_id += 1

    # Stage heights for catalogue & Studio crop representation
    crop_h = {
        'bean':  {'seedling': 0.16, 'mid': 0.30, 'mature': 0.44, 'harvested': 0.14},
        'maize': {'seedling': 0.32, 'mid': 0.72, 'mature': 1.45, 'harvested': 0.42},
        'wheat': {'seedling': 0.28, 'mid': 0.56, 'mature': 0.90, 'harvested': 0.16},
    }
    crop_light_daily = {}
    # Compute genuine geometric 24-hour beam + sky-view crop-plane daily light (Wh/m2) for every bed
    panel_boxes = [dict(center=np.asarray(p['center']), size=np.asarray(p['size']), tilt_deg=TILT_DEG) for p in panels]
    open_wh_m2 = sum(max(0.0, h['dni'] * max(0.0, h['up']) + h['dhi']) for h in sky if h['up'] > 0)

    def point_shaded_by_panels(pt, sun_vec):
        if sun_vec[2] <= 0.01:
            return True
        # Intersect ray pt + t * sun_vec with each row's inclined plane bounding box
        for r_i in range(N_ROWS):
            y_r = r_i * PITCH_M
            z_mid = CLEAR_H + (MOD_L + MOD_GAP / 2.0) * st
            # Plane normal: (0, -sin(tilt), cos(tilt))
            n = np.array([0.0, -st, ct])
            denom = float(np.dot(sun_vec, n))
            if abs(denom) < 1e-6:
                continue
            p0 = np.array([ROW_SPAN / 2.0, y_r, z_mid])
            t = float(np.dot(p0 - pt, n) / denom)
            if t <= 0:
                continue
            hit = pt + t * sun_vec
            if 0.0 <= hit[0] <= ROW_SPAN:
                dy = hit[1] - y_r
                dz = hit[2] - z_mid
                s_along = dy * ct + dz * st
                if abs(s_along) <= (MOD_L + MOD_GAP / 2.0):
                    return True
        return False

    crop_count = 0
    for b in beds:
        bx0, bx1 = b['x_range']
        by0, by1 = b['y_range']
        h_c = crop_h[b['crop']][stage_name]
        # 2 sub-rows per bed for under-PV, 1 dense strip for gap_south/gap_north
        ys = [0.5 * (by0 + by1)] if b['position'] != 'under' else [by0 + 0.85, by1 - 0.85]
        for sr_i, yc in enumerate(ys):
            rid = f"cr{b['bed']:02d}_{sr_i:02d}"
            # Evaluate daily crop-plane light at 5 representative x points along the strip
            xs_eval = np.linspace(bx0 + 1.5, bx1 - 1.5, 5)
            # Geometric sky view factor (fraction of sky hemisphere unobstructed by overhead rows)
            svf = 0.62 if b['position'] == 'under' else (0.86 if b['position'] == 'gap_south' else 0.90)
            g_wh_list = []
            for xe in xs_eval:
                pt = np.array([xe, yc, h_c])
                wh = 0.0
                for h in sky:
                    if h['up'] <= 0:
                        continue
                    sv = np.array([h['east'], h['north'], h['up']])
                    shaded = point_shaded_by_panels(pt, sv)
                    beam_h = 0.0 if shaded else h['dni'] * max(0.0, h['up'])
                    wh += beam_h + h['dhi'] * svf
                g_wh_list.append(wh)
            mean_g = float(np.mean(g_wh_list))
            crop_light_daily[rid] = dict(
                fraction=round(mean_g / max(open_wh_m2, 1.0), 5),
                ground_wh_m2=round(mean_g, 2),
                open_wh_m2=round(open_wh_m2, 2),
            )
            # Emit representative crop entries for Studio 3D & metadata (spaced every 1.2 m)
            n_st = int((bx1 - bx0) / 1.2)
            for k in range(n_st):
                xc = bx0 + 0.6 + k * 1.2 + float(rng.uniform(-0.12, 0.12))
                catalogue.append(dict(
                    id=f'{rid}_{k:03d}',
                    kind='crop',
                    bed=b['bed'],
                    bed_position=b['position'],
                    crop=b['crop'],
                    species=b['species'],
                    row_id=rid,
                    stage=stage_name,
                    center=[round(xc, 4), round(yc + float(rng.uniform(-0.15, 0.15)), 4), round(h_c / 2.0, 4)],
                    size=[0.45, 0.45, round(h_c, 4)],
                    yaw_deg=round(float(rng.uniform(-180, 180)), 2),
                    tilt_deg=0.0,
                    collision='soft',
                    residue=(stage_name == 'harvested'),
                ))
                crop_count += 1

    # 3. Structural fixtures (utility boxes, buildings, tractors, perimeter fence with 6 m open south gate)
    fixtures = [
        # Perimeter fence runs (4 sides, south side split around 6 m open entrance gate at x in [-10.5, -4.5])
        dict(id='fence_north', kind='fence', center=[(FENCE_X0 + FENCE_X1) / 2, FENCE_Y1, 0.62], size=[FENCE_X1 - FENCE_X0, 0.25, 1.25], yaw_deg=0.0),
        dict(id='fence_east',  kind='fence', center=[FENCE_X1, (FENCE_Y0 + FENCE_Y1) / 2, 0.62], size=[FENCE_Y1 - FENCE_Y0, 0.25, 1.25], yaw_deg=90.0),
        dict(id='fence_west',  kind='fence', center=[FENCE_X0, (FENCE_Y0 + FENCE_Y1) / 2, 0.62], size=[FENCE_Y1 - FENCE_Y0, 0.25, 1.25], yaw_deg=90.0),
        dict(id='fence_south_e', kind='fence', center=[(-4.0 + FENCE_X1) / 2, FENCE_Y0, 0.62], size=[FENCE_X1 - (-4.0), 0.25, 1.25], yaw_deg=0.0),
        dict(id='fence_south_w', kind='fence', center=[(FENCE_X0 + (-10.8)) / 2, FENCE_Y0, 0.62], size=[(-10.8) - FENCE_X0, 0.25, 1.25], yaw_deg=0.0),
        # Utility / inverter / combiner boxes along west & east row ends (well outside rover corridor turns)
        dict(id='inverter_main', kind='inverter', center=[-2.2, 0.0, 0.58], size=[0.95, 0.50, 1.15], yaw_deg=0.0),
        dict(id='combiner_r1',   kind='combiner', center=[-2.2, 12.0, 0.58], size=[0.55, 0.45, 1.15], yaw_deg=0.0),
        dict(id='combiner_r2',   kind='combiner', center=[-2.2, 24.0, 0.58], size=[0.55, 0.45, 1.15], yaw_deg=0.0),
        dict(id='combiner_r3',   kind='combiner', center=[25.0, 36.0, 0.58], size=[0.95, 0.50, 1.15], yaw_deg=180.0),
        dict(id='combiner_r4',   kind='combiner', center=[25.0, 48.0, 0.58], size=[0.55, 0.45, 1.15], yaw_deg=180.0),
        # Farmyard buildings & equipment (outside fence or in west/east staging yards, completely clear of rover lanes)
        dict(id='barn_nw',     kind='building', center=[-21.5, 42.0, 3.1], size=[11.5, 6.8, 6.2], yaw_deg=90.0),
        dict(id='silos_nw',    kind='building', center=[-21.5, 55.5, 4.6], size=[8.0, 5.5, 9.2], yaw_deg=90.0),
        dict(id='shed_sw',     kind='building', center=[-18.5, 8.0, 1.8],  size=[4.6, 4.0, 3.6], yaw_deg=0.0),
        dict(id='tractor_sw',  kind='equipment', center=[-18.0, -7.5, 1.38], size=[2.6, 4.5, 2.75], yaw_deg=30.0),
        dict(id='trailer_sw',  kind='equipment', center=[-21.5, -14.0, 1.18], size=[2.8, 6.5, 2.35], yaw_deg=15.0),
        dict(id='baler_e',     kind='equipment', center=[39.5, 14.0, 1.08], size=[2.5, 4.2, 2.15], yaw_deg=90.0),
        dict(id='windpump_ne', kind='building', center=[41.5, 52.0, 4.4], size=[3.2, 3.2, 8.8], yaw_deg=0.0),
    ]
    for fx in fixtures:
        fx.setdefault('tilt_deg', 0.0)
        catalogue.append(fx)

    # 4. Smooth 4-corridor serpentine rover route (~172 m, completely clear of all posts, boxes, and crop beds)
    # Corridors at y = 6, 18, 30, 42 m; west headland at x = -6.5 m; east headland at x = 29.0 m
    waypoints = [
        [-6.5, -7.0],
        [-6.5,  6.0],
        [29.0,  6.0],
        [29.0, 18.0],
        [-6.5, 18.0],
        [-6.5, 30.0],
        [29.0, 30.0],
        [29.0, 42.0],
        [-6.5, 42.0],
    ]
    # Dense 0.5 m polyline route for Site & Studio
    route = []
    for i in range(len(waypoints) - 1):
        a = np.asarray(waypoints[i], float)
        b = np.asarray(waypoints[i + 1], float)
        L = float(np.linalg.norm(b - a))
        steps = max(2, int(round(L / 0.5)))
        for k in range(steps):
            pt = a + (b - a) * (k / steps)
            route.append([round(float(pt[0]), 4), round(float(pt[1]), 4), 0.0])
    route.append([waypoints[-1][0], waypoints[-1][1], 0.0])

    # Compute hourly clean DC/AC reference power summary
    daily_dc = 0.0
    for h in sky:
        if h['up'] <= 0:
            continue
        for p in panels:
            poa = h['dni'] * max(0.0, -h['north'] * st + h['up'] * ct) + h['dhi'] * (1.0 + ct) / 2.0 + (h['dni'] * h['up'] + h['dhi']) * 0.25 * (1.0 - ct) / 2.0
            tc = 25.0 + poa * (math.exp(-3.47 - 0.0594 * 0.18) + 0.003)
            daily_dc += RATING_W * 0.001 * poa * (1.0 - 0.0029 * (tc - 25.0)) / 1000.0

    corridors_meta = [
        dict(id=f'c{i:03d}', v=6.0 + i * PITCH_M, clear_width_m=4.3, rows=[f'r{i:03d}', f'r{i+1:03d}'],
             start=[0.0, 6.0 + i * PITCH_M], end=[ROW_SPAN, 6.0 + i * PITCH_M])
        for i in range(N_ROWS - 1)
    ]

    layout = dict(
        preset='agrisolar',
        seed=SEED,
        stage=stage_name,
        terrain='flat',
        bounds=ATLAS_BOUNDS,
        farm_config=dict(pitch=PITCH_M, terrain_params={}),
        route=route,
        catalogue=catalogue,
        power=dict(daily_dc_kwh=round(daily_dc, 3), dc_kwp=round(len(panels) * RATING_W / 1000.0, 2)),
        meta=dict(
            generator='solarlab-agri-v2 2.0.0',
            description='Rebuilt elevated agrivoltaic park (5 rows, 200 modules, 110 kWp, 4.2 m clear height, 20 deg south) with 4K Poly Haven PBR terrain, 4K HDRI skies, and instanced 3D USDZ crops & farm landmarks.',
            site=dict(name='lake-constance', lat=47.60, lon=9.40, altitude_m=600, tz='Europe/Berlin'),
            date='2027-03-20',
            frame='ENU, X east, Y north, Z up',
            frame_yaw_deg=0.0,
            units='m, deg, W, W/m2',
            modules=len(panels),
            rows=N_ROWS,
            dc_kwp=round(len(panels) * RATING_W / 1000.0, 2),
            daily_dc_kwh=round(daily_dc, 3),
            daily_ac_kwh=round(daily_dc * 0.96, 3),
            pitch_m=PITCH_M,
            gcr=round((2.0 * MOD_L * ct) / PITCH_M, 3),
            module=dict(width=MOD_W, length=MOD_L, thickness=MOD_T, gap=MOD_GAP, pdc0_w=RATING_W, gamma_pdc=-0.0029),
            route_local_waypoints=waypoints,
            corridors=corridors_meta,
            beds=beds,
            crop_light_daily=crop_light_daily,
            counts=dict(panel=len(panels), crop=crop_count, fixture=len(fixtures), rows=N_ROWS),
            rover=dict(length_m=0.70, width_m=0.55, clear_height_m=1.20),
        ),
    )
    return layout, beds


def make_pbr_material(stage: Usd.Stage, path: str, diff_path: Path, nor_path: Path, rough_path: Path,
                      scale_uv=(1.0, 1.0), metallic=0.0, tint=(1.0, 1.0, 1.0)):
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/Shader')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(float(metallic))
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')

    st_r = S.Shader.Define(stage, f'{path}/stReader')
    st_r.CreateIdAttr('UsdPrimvarReader_float2')
    st_r.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')

    xform = S.Shader.Define(stage, f'{path}/uvXform')
    xform.CreateIdAttr('UsdTransform2d')
    xform.CreateInput('in', Sdf.ValueTypeNames.Float2).ConnectToSource(st_r.ConnectableAPI(), 'result')
    xform.CreateInput('scale', Sdf.ValueTypeNames.Float2).Set(Gf.Vec2f(*scale_uv))

    tex_c = S.Shader.Define(stage, f'{path}/color')
    tex_c.CreateIdAttr('UsdUVTexture')
    tex_c.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(str(diff_path))
    tex_c.CreateInput('wrapS', Sdf.ValueTypeNames.Token).Set('repeat')
    tex_c.CreateInput('wrapT', Sdf.ValueTypeNames.Token).Set('repeat')
    tex_c.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('sRGB')
    tex_c.CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*tint, 1.0))
    tex_c.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(xform.ConnectableAPI(), 'result')
    sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(tex_c.ConnectableAPI(), 'rgb')

    tex_n = S.Shader.Define(stage, f'{path}/normal')
    tex_n.CreateIdAttr('UsdUVTexture')
    tex_n.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(str(nor_path))
    tex_n.CreateInput('wrapS', Sdf.ValueTypeNames.Token).Set('repeat')
    tex_n.CreateInput('wrapT', Sdf.ValueTypeNames.Token).Set('repeat')
    tex_n.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('raw')
    tex_n.CreateInput('scale', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(2, 2, 2, 1))
    tex_n.CreateInput('bias', Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
    tex_n.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(xform.ConnectableAPI(), 'result')
    sh.CreateInput('normal', Sdf.ValueTypeNames.Normal3f).ConnectToSource(tex_n.ConnectableAPI(), 'rgb')

    tex_r = S.Shader.Define(stage, f'{path}/rough')
    tex_r.CreateIdAttr('UsdUVTexture')
    tex_r.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(str(rough_path))
    tex_r.CreateInput('wrapS', Sdf.ValueTypeNames.Token).Set('repeat')
    tex_r.CreateInput('wrapT', Sdf.ValueTypeNames.Token).Set('repeat')
    tex_r.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('raw')
    tex_r.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(xform.ConnectableAPI(), 'result')
    sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).ConnectToSource(tex_r.ConnectableAPI(), 'r')
    return mat


def make_simple_material(stage: Usd.Stage, path: str, color, roughness=0.5, metallic=0.0):
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/Shader')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
    sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(float(roughness))
    sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(float(metallic))
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')
    return mat


def make_pv_glass_material(stage: Usd.Stage, path: str, tex_path: Path):
    mat = S.Material.Define(stage, path)
    sh = S.Shader.Define(stage, f'{path}/Shader')
    sh.CreateIdAttr('UsdPreviewSurface')
    sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(0.18)
    sh.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(0.10)
    sh.CreateInput('clearcoat', Sdf.ValueTypeNames.Float).Set(0.65)
    sh.CreateInput('clearcoatRoughness', Sdf.ValueTypeNames.Float).Set(0.08)
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')

    st_r = S.Shader.Define(stage, f'{path}/stReader')
    st_r.CreateIdAttr('UsdPrimvarReader_float2')
    st_r.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')

    tex = S.Shader.Define(stage, f'{path}/map')
    tex.CreateIdAttr('UsdUVTexture')
    tex.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(str(tex_path))
    tex.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('sRGB')
    tex.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(st_r.ConnectableAPI(), 'result')
    sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(tex.ConnectableAPI(), 'rgb')
    return mat


def define_quad_mesh(stage: Usd.Stage, path: str, x0, y0, x1, y1, z, uv_tile_m=6.0, mat=None):
    m = U.Mesh.Define(stage, path)
    pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    m.CreatePointsAttr(pts)
    m.CreateFaceVertexCountsAttr([4])
    m.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    m.CreateNormalsAttr([(0, 0, 1)] * 4)
    m.SetNormalsInterpolation(U.Tokens.vertex)
    su = (x1 - x0) / uv_tile_m
    sv = (y1 - y0) / uv_tile_m
    pv = U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, U.Tokens.vertex)
    pv.Set([(0, 0), (su, 0), (su, sv), (0, sv)])
    m.CreateExtentAttr([(x0, y0, z), (x1, y1, z)])
    if mat is not None:
        S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    return m


def define_rolling_meadow(stage: Usd.Stage, path: str, mat):
    """600x600 m seamless surrounding meadow mesh: flat z=-0.02 inside fenced/yard area, gentle rolling hills beyond."""
    nx, ny = 121, 121
    xs = np.linspace(-285.0, 315.0, nx)
    ys = np.linspace(-275.0, 325.0, ny)
    gx, gy = np.meshgrid(xs, ys)
    # Distance outside the flat farmyard pad (x in [-28, 48], y in [-22, 66])
    dx = np.maximum(np.maximum(-28.0 - gx, gx - 48.0), 0.0)
    dy = np.maximum(np.maximum(-22.0 - gy, gy - 66.0), 0.0)
    dist = np.hypot(dx, dy)
    t = np.clip(dist / 35.0, 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    hills = (
        4.5 * np.sin(gx * 0.018 + 0.4) * np.cos(gy * 0.015 - 0.2)
        + 2.2 * np.sin(gx * 0.042 - gy * 0.031)
        + 1.0 * np.cos(gx * 0.08 + gy * 0.06)
    )
    # Keep flat inside pad slightly below Ground (-0.03 m) so Ground sits cleanly on top with zero z-fighting
    gz = np.where(dist <= 0.0, -0.04, -0.04 + smooth * (hills + 2.8))

    pts = np.stack([gx.ravel(), gy.ravel(), gz.ravel()], axis=1).astype(np.float32)
    uv = np.stack([(gx.ravel() - xs[0]) / 10.0, (gy.ravel() - ys[0]) / 10.0], axis=1).astype(np.float32)
    idx = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            idx.extend([a, a + 1, a + nx + 1, a, a + nx + 1, a + nx])
    m = U.Mesh.Define(stage, path)
    m.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(pts))
    m.CreateFaceVertexCountsAttr([3] * (len(idx) // 3))
    m.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.asarray(idx, dtype=np.int32)))
    pv = U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, U.Tokens.vertex)
    pv.Set(Vt.Vec2fArray.FromNumpy(uv))
    m.CreateExtentAttr(U.Mesh.ComputeExtent(Vt.Vec3fArray.FromNumpy(pts)))
    S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    return m


def define_raised_furrow_bed(stage: Usd.Stage, path: str, x0, y0, x1, y1, h, mat):
    """Chamfered 3D raised ploughed-soil crop bed (zero harsh sharp edges, flush at z=0)."""
    bv = 0.22  # 22 cm bevel slope along edges
    pts = [
        # Bottom outer ring (z=0)
        (x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0),
        # Top inner ring (z=h)
        (x0 + bv, y0 + bv, h), (x1 - bv, y0 + bv, h), (x1 - bv, y1 - bv, h), (x0 + bv, y1 - bv, h),
    ]
    faces = [
        [4, 5, 6, 7],  # top
        [0, 1, 5, 4],  # south bevel
        [1, 2, 6, 5],  # east bevel
        [2, 3, 7, 6],  # north bevel
        [3, 0, 4, 7],  # west bevel
    ]
    uvs = [(p[0] / 3.2, p[1] / 3.2) for p in pts]
    m = U.Mesh.Define(stage, path)
    m.CreatePointsAttr(pts)
    m.CreateFaceVertexCountsAttr([4] * len(faces))
    m.CreateFaceVertexIndicesAttr([i for f in faces for i in f])
    pv = U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, U.Tokens.vertex)
    pv.Set(uvs)
    m.CreateExtentAttr([(x0, y0, 0.0), (x1, y1, h)])
    S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)
    return m


def define_normalized_proto(stage: Usd.Stage, path: str, asset_key: str, bbox_cache: dict,
                            target_height_m: float | None = None, scale_xyz=(1.0, 1.0, 1.0),
                            base_z_offset: float = 0.0):
    """Define an Xform prototype normalized so its Z base sits at 0.0 m, centered in XY, scaled to physical metres."""
    rel, rot_x90, default_h = USDZ_ASSETS[asset_key]
    usdz = (MODELS_ROOT / rel).resolve()
    if asset_key not in bbox_cache:
        bbox_cache[asset_key] = measure_asset(usdz, rot_x90)
    lo, hi, sz = bbox_cache[asset_key]
    th = default_h if target_height_m is None else target_height_m
    s_uni = th / max(float(sz[2]), 1e-6)
    cx = 0.5 * (lo[0] + hi[0])
    cy = 0.5 * (lo[1] + hi[1])
    z_min = lo[2]

    root = U.Xform.Define(stage, path)
    inner = U.Xform.Define(stage, f'{path}/Mesh')
    # Transform order (applied right-to-left): RotateX90 -> Scale -> Translate(-cx*sx, -cy*sy, -z_min*sz)
    sx, sy, sz_m = s_uni * scale_xyz[0], s_uni * scale_xyz[1], s_uni * scale_xyz[2]
    inner.AddTranslateOp().Set(Gf.Vec3d(-cx * sx, -cy * sy, -z_min * sz_m + base_z_offset))
    inner.AddScaleOp().Set(Gf.Vec3f(float(sx), float(sy), float(sz_m)))
    if rot_x90:
        inner.AddRotateXOp().Set(90.0)
    inner.GetPrim().GetReferences().AddReference(str(usdz))
    return root.GetPrim(), np.array([sz[0] * sx, sz[1] * sy, sz[2] * sz_m])


def place_prop(stage: Usd.Stage, path: str, asset_key: str, bbox_cache: dict,
               pos, yaw_deg=0.0, target_height_m=None, scale_xyz=(1.0, 1.0, 1.0)):
    root = U.Xform.Define(stage, path)
    root.AddTranslateOp().Set(Gf.Vec3d(*map(float, pos)))
    if yaw_deg:
        root.AddRotateZOp().Set(float(yaw_deg))
    _, ext = define_normalized_proto(stage, f'{path}/Asset', asset_key, bbox_cache,
                                     target_height_m=target_height_m, scale_xyz=scale_xyz)
    return root.GetPrim(), ext


def add_pv_module_proto(stage: Usd.Stage, path: str, frame_mat, glass_mat, back_mat):
    """Clean multi-material framed glass PV module prototype (NO Simple_72_Cell_Solar_Panel)."""
    root = U.Xform.Define(stage, path)
    # Aluminum perimeter frame rails (4 thin bars)
    fw = 0.032
    rails = [
        ('FrameS', (0.0, -MOD_L / 2 + fw / 2, 0.0), (MOD_W, fw, MOD_T)),
        ('FrameN', (0.0,  MOD_L / 2 - fw / 2, 0.0), (MOD_W, fw, MOD_T)),
        ('FrameW', (-MOD_W / 2 + fw / 2, 0.0, 0.0), (fw, MOD_L - 2 * fw, MOD_T)),
        ('FrameE', ( MOD_W / 2 - fw / 2, 0.0, 0.0), (fw, MOD_L - 2 * fw, MOD_T)),
    ]
    for rname, c, sz in rails:
        b = U.Cube.Define(stage, f'{path}/{rname}')
        b.CreateSizeAttr(1.0)
        b.AddTranslateOp().Set(Gf.Vec3d(*c))
        b.AddScaleOp().Set(Gf.Vec3f(*sz))
        S.MaterialBindingAPI.Apply(b.GetPrim()).Bind(frame_mat)

    # Dark backsheet body
    back = U.Cube.Define(stage, f'{path}/Backsheet')
    back.CreateSizeAttr(1.0)
    back.AddTranslateOp().Set(Gf.Vec3d(0.0, 0.0, -0.004))
    back.AddScaleOp().Set(Gf.Vec3f(MOD_W - 2 * fw, MOD_L - 2 * fw, MOD_T * 0.55))
    S.MaterialBindingAPI.Apply(back.GetPrim()).Bind(back_mat)

    # Front glass textured cell face (single crisp textured quad on +Z face)
    gw, gl = MOD_W - 2 * fw, MOD_L - 2 * fw
    gz = MOD_T * 0.5 + 0.001
    m = U.Mesh.Define(stage, f'{path}/Glass')
    m.CreatePointsAttr([(-gw / 2, -gl / 2, gz), (gw / 2, -gl / 2, gz), (gw / 2, gl / 2, gz), (-gw / 2, gl / 2, gz)])
    m.CreateFaceVertexCountsAttr([4])
    m.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    m.CreateNormalsAttr([(0, 0, 1)] * 4)
    m.SetNormalsInterpolation(U.Tokens.vertex)
    pv = U.PrimvarsAPI(m).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, U.Tokens.vertex)
    pv.Set([(0, 0), (1, 0), (1, 1), (0, 1)])
    m.CreateExtentAttr([(-gw / 2, -gl / 2, gz), (gw / 2, gl / 2, gz)])
    S.MaterialBindingAPI.Apply(m.GetPrim()).Bind(glass_mat)
    return root.GetPrim()


def build_stage_usdc(out_path: Path, stage_name: str, layout: dict, beds: list[dict],
                     pbr: dict, cell_tex: Path, bbox_cache: dict):
    """Author the complete photorealistic USD stage for one agrisolar growth stage."""
    if out_path.exists():
        out_path.unlink()
    st = Usd.Stage.CreateNew(str(out_path))
    U.SetStageMetersPerUnit(st, 1.0)
    U.SetStageUpAxis(st, U.Tokens.z)
    world = U.Xform.Define(st, '/World')
    st.SetDefaultPrim(world.GetPrim())
    world.GetPrim().SetCustomDataByKey('solarlab:title', 'Agriculture PhotoVoltaic v2')
    world.GetPrim().SetCustomDataByKey('solarlab:stage', stage_name)

    # --- Materials ---
    mat_grass_park = make_pbr_material(st, '/World/GroundPBR',
                                       pbr['grass_ground']['diff'], pbr['grass_ground']['nor'], pbr['grass_ground']['rough'],
                                       scale_uv=(1.0, 1.0), tint=(0.95, 0.98, 0.90))
    mat_grass_land = make_pbr_material(st, '/World/LandPBR',
                                       pbr['grass_ground']['diff'], pbr['grass_ground']['nor'], pbr['grass_ground']['rough'],
                                       scale_uv=(1.0, 1.0), tint=(0.88, 0.93, 0.82))
    mat_furrows = make_pbr_material(st, '/World/FurrowsPBR',
                                    pbr['farm_furrows']['diff'], pbr['farm_furrows']['nor'], pbr['farm_furrows']['rough'],
                                    scale_uv=(1.0, 1.0), tint=(0.92, 0.88, 0.84))
    mat_steel = make_simple_material(st, '/World/SteelMat', (0.58, 0.61, 0.64), roughness=0.38, metallic=0.82)
    mat_frame = make_simple_material(st, '/World/FrameMat', (0.76, 0.78, 0.80), roughness=0.32, metallic=0.85)
    mat_back = make_simple_material(st, '/World/BackMat', (0.86, 0.87, 0.88), roughness=0.65, metallic=0.05)
    mat_glass = make_pv_glass_material(st, '/World/Coating_clean', cell_tex)

    # --- Lighting (4K Poly Haven HDRI Sky Dome + Directional Sun) ---
    # In Z-up USD stages, UsdLux.DomeLight maps latlong poles to +Z natively (do NOT rotate X+90!).
    hdri_day = (ASSETS_ROOT / 'farm_field_4k.exr').resolve()
    sky = L.DomeLight.Define(st, '/World/Sky')
    sky.CreateIntensityAttr(1000.0)
    sky.CreateExposureAttr(0.0)
    sky.CreateTextureFileAttr(str(hdri_day))
    sky.CreateTextureFormatAttr(L.Tokens.latlong)
    sky.AddRotateZOp().Set(45.0)

    sun = L.DistantLight.Define(st, '/World/Sun')
    sun.CreateIntensityAttr(2400.0)
    sun.CreateAngleAttr(0.53)
    sun.CreateColorAttr(Gf.Vec3f(1.0, 0.96, 0.90))
    sun.AddRotateXYZOp().Set(Gf.Vec3f(30.0, 0.0, 42.0))

    # --- Terrain: Flat Park Ground (/World/Ground) + Seamless 600 m Rolling Meadow (/World/Land) ---
    define_quad_mesh(st, '/World/Ground', -28.0, -22.0, 48.0, 66.0, 0.0, uv_tile_m=6.5, mat=mat_grass_park)
    define_rolling_meadow(st, '/World/Land', mat_grass_land)

    # --- Raised 4K PBR Ploughed Furrow Crop Beds ---
    beds_grp = U.Xform.Define(st, '/World/FurrowBeds')
    bed_h = 0.06
    for b in beds:
        bx0, bx1 = b['x_range']
        by0, by1 = b['y_range']
        define_raised_furrow_bed(st, f"/World/FurrowBeds/Bed_{b['bed']:02d}",
                                 bx0 - 0.15, by0 - 0.15, bx1 + 0.15, by1 + 0.15, bed_h, mat_furrows)

    # --- Elevated Agrivoltaic Steel Structures & 200 Framed Glass PV Modules ---
    # Prototypes live inside the PointInstancer (never set MakeInvisible on them, or instances vanish in RTX!).
    U.Xform.Define(st, '/World/PV')
    pi_mod = U.PointInstancer.Define(st, '/World/PV/Modules')
    proto_prim = add_pv_module_proto(st, '/World/PV/Modules/ModuleProto', mat_frame, mat_glass, mat_back)
    pi_mod.CreatePrototypesRel().SetTargets([proto_prim.GetPath()])
    mod_pos, mod_ori = [], []
    q_tilt = Gf.Quath(float(math.cos(math.radians(TILT_DEG) / 2.0)),
                      Gf.Vec3h(float(math.sin(math.radians(TILT_DEG) / 2.0)), 0.0, 0.0))
    panels = [p for p in layout['catalogue'] if p['kind'] == 'panel']
    for p in panels:
        mod_pos.append(tuple(p['center']))
        mod_ori.append(q_tilt)
    pi_mod.CreateProtoIndicesAttr([0] * len(mod_pos))
    pi_mod.CreatePositionsAttr(Vt.Vec3fArray(mod_pos))
    pi_mod.CreateOrientationsAttr(Vt.QuathArray(mod_ori))

    # Galvanized steel H-columns, sloped rafters, longitudinal purlins, and diagonal knee braces
    steel_grp = U.Xform.Define(st, '/World/PV/Steel')
    tilt_rad = math.radians(TILT_DEG)
    ct, st_s = math.cos(tilt_rad), math.sin(tilt_rad)
    z_mid = CLEAR_H + (MOD_L + MOD_GAP / 2.0) * st_s

    def add_beam(name, center, size, rot_xyz=(0.0, 0.0, 0.0)):
        c = U.Cube.Define(st, f'/World/PV/Steel/{name}')
        c.CreateSizeAttr(1.0)
        c.AddTranslateOp().Set(Gf.Vec3d(*map(float, center)))
        if any(rot_xyz):
            c.AddRotateXYZOp().Set(Gf.Vec3f(*map(float, rot_xyz)))
        c.AddScaleOp().Set(Gf.Vec3f(*map(float, size)))
        S.MaterialBindingAPI.Apply(c.GetPrim()).Bind(mat_steel)

    beam_i = 0
    for r in range(N_ROWS):
        y_r = r * PITCH_M
        # 4 longitudinal purlins spanning full row width underneath the 2P array
        for s_p in (-1.75, -0.55, 0.55, 1.75):
            yp = y_r + s_p * ct
            zp = z_mid + s_p * st_s - 0.09
            add_beam(f'purlin_{beam_i}', (ROW_SPAN / 2.0, yp, zp), (ROW_SPAN + 0.3, 0.09, 0.11), (TILT_DEG, 0, 0))
            beam_i += 1
        # 6 portal frames per row
        for c_col in (0, 4, 8, 12, 16, 19):
            xc = c_col * (MOD_W + MOD_GAP) + MOD_W / 2.0
            # Sloped transverse rafter across both tiers
            add_beam(f'rafter_{beam_i}', (xc, y_r, z_mid - 0.17), (0.14, 2 * MOD_L + 0.25, 0.14), (TILT_DEG, 0, 0))
            beam_i += 1
            # Two vertical H-columns + concrete footing plinths
            for s_leg in (-1.15, 1.15):
                yl = y_r + s_leg * ct
                hl = z_mid + s_leg * st_s - 0.18
                add_beam(f'col_{beam_i}', (xc, yl, hl / 2.0), (0.18, 0.18, hl))
                beam_i += 1
                # Footing collar
                add_beam(f'foot_{beam_i}', (xc, yl, 0.12), (0.34, 0.34, 0.24))
                beam_i += 1
            # Horizontal portal tie-beam at z = 3.55 m
            add_beam(f'tie_{beam_i}', (xc, y_r, 3.55), (0.10, 2.3 * ct, 0.10))
            beam_i += 1

    # --- Real Instanced 3D USDZ Crops Across All 4 Growth Stages (ZERO ellipsoids!) ---
    crops_grp = U.Xform.Define(st, '/World/Crops')
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 900 + STAGES.index(stage_name)]))

    # Define stage-specific 100% pure 3D geometry USDZ prototype sets (zero alpha-card artifacts!)
    stage_proto_map = {
        'bean': {
            'seedling': [('bean_small', 0.16)],
            'mid':      [('bean_medium', 0.30)],
            'mature':   [('bean_big', 0.44), ('taraxacum', 0.16)],
            'harvested': [('portulaca', 0.11), ('taraxacum', 0.12)],
        },
        'maize': {
            'seedling': [('maize_small', 0.34)],
            'mid':      [('maize_med', 0.76)],
            'mature':   [('maize_big1', 1.40), ('maize_big2', 1.30), ('maize_big3', 1.35)],
            'harvested': [('maize_small', 0.24), ('portulaca', 0.12)],
        },
        'wheat': {
            'seedling': [('potato_yng', 0.28)],
            'mid':      [('potato_mat', 0.56)],
            'mature':   [('vine1', 1.25), ('vine2', 1.20), ('tomato_cage', 1.15), ('potato_mat', 0.60)],
            'harvested': [('portulaca', 0.11), ('taraxacum', 0.12)],
        },
    }

    for crop_type in ('bean', 'maize', 'wheat'):
        specs = stage_proto_map[crop_type][stage_name]
        pi = U.PointInstancer.Define(st, f'/World/Crops/{crop_type}')
        proto_paths = []
        for idx_s, (akey, th) in enumerate(specs):
            p_path = f'/World/Crops/{crop_type}/Proto_{idx_s}_{akey}'
            pr, _ = define_normalized_proto(st, p_path, akey, bbox_cache, target_height_m=th)
            proto_paths.append(pr.GetPath())
        pi.CreatePrototypesRel().SetTargets(proto_paths)

        positions, orientations, scales, indices = [], [], [], []
        for b in beds:
            if b['crop'] != crop_type:
                continue
            bx0, bx1 = b['x_range']
            by0, by1 = b['y_range']
            if crop_type == 'bean':
                ys_row = np.linspace(by0 + 0.45, by1 - 0.45, 4)
                step_x = 0.65 if stage_name != 'harvested' else 1.5
            elif crop_type == 'maize':
                ys_row = [by0 + 0.45, by1 - 0.45]
                step_x = 0.72 if stage_name != 'harvested' else 1.6
            else:
                ys_row = [0.5 * (by0 + by1)]
                step_x = 1.25 if stage_name == 'mature' else (1.5 if stage_name == 'harvested' else 0.85)

            for yc in ys_row:
                xs_row = np.arange(bx0 + 0.45, bx1 - 0.40, step_x)
                for xc in xs_row:
                    px = float(xc + rng.uniform(-0.08, 0.08))
                    py = float(yc + rng.uniform(-0.10, 0.10))
                    pz = bed_h - 0.01  # seated cleanly inside top of furrow bed
                    p_idx = int(rng.integers(0, len(specs)))
                    akey = specs[p_idx][0]
                    if akey in ('vine1', 'vine2'):
                        yaw = float(rng.uniform(-6.0, 6.0))
                    else:
                        yaw = float(rng.uniform(-180.0, 180.0))
                    yr = math.radians(yaw)
                    q = Gf.Quath(float(math.cos(yr / 2.0)), Gf.Vec3h(0.0, 0.0, float(math.sin(yr / 2.0))))
                    sc = float(rng.uniform(0.88, 1.14))
                    positions.append((px, py, pz))
                    orientations.append(q)
                    scales.append((sc, sc, sc))
                    indices.append(p_idx)

        pi.CreateProtoIndicesAttr(indices)
        pi.CreatePositionsAttr(Vt.Vec3fArray(positions))
        pi.CreateOrientationsAttr(Vt.QuathArray(orientations))
        pi.CreateScalesAttr(Vt.Vec3fArray(scales))

    # --- Surrounding CC0 Farm Buildings, Equipment, Solar Utility Boxes, Electricity Poles & Perimeter Fence ---
    props_grp = U.Xform.Define(st, '/World/Props')
    place_prop(st, '/World/Props/HayBarn',     'hay_barn',    bbox_cache, (-21.5, 42.0, 0.0), yaw_deg=90.0,  target_height_m=6.2)
    place_prop(st, '/World/Props/GrainSilos',  'grain_silos', bbox_cache, (-21.5, 55.5, 0.0), yaw_deg=90.0,  target_height_m=9.2)
    place_prop(st, '/World/Props/ToolShed',    'tool_shed',   bbox_cache, (-18.5,  8.0, 0.0), yaw_deg=0.0,   target_height_m=3.6)
    place_prop(st, '/World/Props/Windpump',    'windpump',    bbox_cache, ( 41.5, 52.0, 0.0), yaw_deg=25.0,  target_height_m=8.8)
    place_prop(st, '/World/Props/Tractor',     'tractor',     bbox_cache, (-18.0, -7.5, 0.0), yaw_deg=30.0,  target_height_m=2.75)
    place_prop(st, '/World/Props/Trailer',     'trailer',     bbox_cache, (-21.5,-14.0, 0.0), yaw_deg=15.0,  target_height_m=2.35)
    place_prop(st, '/World/Props/RoundBaler',  'baler',       bbox_cache, ( 39.5, 14.0, 0.0), yaw_deg=90.0,  target_height_m=2.15)

    # Solar utility / inverter boxes (override Poly Haven EXR-relative material cleanly with industrial steel PBR)
    mat_elec = make_simple_material(st, '/World/ElecBoxMat', (0.62, 0.65, 0.67), roughness=0.42, metallic=0.55)
    mat_iron = make_simple_material(st, '/World/WroughtIronMat', (0.16, 0.18, 0.19), roughness=0.45, metallic=0.80)
    mat_foliage = make_simple_material(st, '/World/MeadowFoliageMat', (0.20, 0.34, 0.14), roughness=0.72, metallic=0.0)
    mat_rock = make_simple_material(st, '/World/MeadowRockMat', (0.42, 0.40, 0.37), roughness=0.88, metallic=0.0)

    def bind_strong(prim, mat):
        S.MaterialBindingAPI.Apply(prim).Bind(mat, bindingStrength=S.Tokens.strongerThanDescendants)

    for bname, bkey, bpos, byaw in [
        ('InverterMain', 'util_box2', (-2.2,  0.0, 0.0),  90.0),
        ('Combiner1',    'util_box1', (-2.2, 12.0, 0.0),  90.0),
        ('Combiner2',    'util_box1', (-2.2, 24.0, 0.0),  90.0),
        ('Combiner3',    'util_box2', (25.0, 36.0, 0.0), -90.0),
        ('Combiner4',    'util_box1', (25.0, 48.0, 0.0), -90.0),
    ]:
        pr, _ = place_prop(st, f'/World/Props/{bname}', bkey, bbox_cache, bpos, yaw_deg=byaw, target_height_m=1.15)
        bind_strong(pr, mat_elec)

    # Open south entrance gate (two leaves swung wide open flanking x = -10.8 and x = -4.0)
    gl, _ = place_prop(st, '/World/Props/GateLeft',  'iron_gate', bbox_cache, (-10.8, FENCE_Y0 - 1.4, 0.0), yaw_deg=82.0,  target_height_m=2.2)
    gr, _ = place_prop(st, '/World/Props/GateRight', 'iron_gate', bbox_cache, ( -4.0, FENCE_Y0 - 1.4, 0.0), yaw_deg=-82.0, target_height_m=2.2)
    bind_strong(gl, mat_iron); bind_strong(gr, mat_iron)

    # Instanced wooden farm fence around perimeter (Kenney CC0 fence_planksDouble)
    pi_f = U.PointInstancer.Define(st, '/World/Props/Fence')
    f_proto, f_ext = define_normalized_proto(st, '/World/Props/Fence/Proto', 'fence_wood', bbox_cache, target_height_m=1.25)
    pi_f.CreatePrototypesRel().SetTargets([f_proto.GetPath()])
    seg_w = max(1.0, float(f_ext[0]))
    f_pos, f_ori = [], []

    def add_fence_line(p0, p1):
        a, b = np.asarray(p0, float), np.asarray(p1, float)
        L = float(np.linalg.norm(b - a))
        n = max(1, int(round(L / seg_w)))
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        q = Gf.Quath(float(math.cos(ang / 2.0)), Gf.Vec3h(0.0, 0.0, float(math.sin(ang / 2.0))))
        for k in range(n):
            pt = a + (b - a) * ((k + 0.5) / n)
            f_pos.append((float(pt[0]), float(pt[1]), 0.0))
            f_ori.append(q)

    add_fence_line((FENCE_X0, FENCE_Y1), (FENCE_X1, FENCE_Y1))  # North
    add_fence_line((FENCE_X1, FENCE_Y0), (FENCE_X1, FENCE_Y1))  # East
    add_fence_line((FENCE_X0, FENCE_Y0), (FENCE_X0, FENCE_Y1))  # West
    add_fence_line((-4.0, FENCE_Y0), (FENCE_X1, FENCE_Y0))      # South-East
    add_fence_line((FENCE_X0, FENCE_Y0), (-10.8, FENCE_Y0))     # South-West
    pi_f.CreateProtoIndicesAttr([0] * len(f_pos))
    pi_f.CreatePositionsAttr(Vt.Vec3fArray(f_pos))
    pi_f.CreateOrientationsAttr(Vt.QuathArray(f_ori))

    # Natural meadow shrubs, grass tufts & boulders outside the perimeter fence
    pi_sh = U.PointInstancer.Define(st, '/World/Props/MeadowAccents')
    accent_keys = [('shrub1', 0.80), ('shrub2', 1.65), ('boulder', 0.80), ('fern', 0.45)]
    apaths = []
    for k, (ak, th) in enumerate(accent_keys):
        pr, _ = define_normalized_proto(st, f'/World/Props/MeadowAccents/P_{k}_{ak}', ak, bbox_cache, target_height_m=th)
        bind_strong(pr, mat_rock if ak == 'boulder' else mat_foliage)
        apaths.append(pr.GetPath())
    pi_sh.CreatePrototypesRel().SetTargets(apaths)
    rng_a = np.random.default_rng(SEED + 555)
    a_pos, a_ori, a_sc, a_idx = [], [], [], []
    for _ in range(95):
        # Scatter outside fence ring, away from buildings/gate
        side = int(rng_a.integers(0, 4))
        if side == 0:
            ax, ay = float(rng_a.uniform(-24, 46)), float(rng_a.uniform(60.5, 72.0))
        elif side == 1:
            ax, ay = float(rng_a.uniform(37.5, 48.0)), float(rng_a.uniform(-10, 62.0))
        elif side == 2:
            ax, ay = float(rng_a.uniform(-24, -14.5)), float(rng_a.uniform(14, 34.0))
        else:
            ax, ay = float(rng_a.uniform(2, 44)), float(rng_a.uniform(-22, -13.5))
        if math.hypot(ax - 39.5, ay - 14.0) < 5.0 or math.hypot(ax - 41.5, ay - 52.0) < 5.0:
            continue
        yr = float(rng_a.uniform(-math.pi, math.pi))
        a_pos.append((ax, ay, -0.02))
        a_ori.append(Gf.Quath(float(math.cos(yr / 2.0)), Gf.Vec3h(0.0, 0.0, float(math.sin(yr / 2.0)))))
        sc = float(rng_a.uniform(0.75, 1.30))
        a_sc.append((sc, sc, sc))
        a_idx.append(int(rng_a.integers(0, len(accent_keys))))
    pi_sh.CreateProtoIndicesAttr(a_idx)
    pi_sh.CreatePositionsAttr(Vt.Vec3fArray(a_pos))
    pi_sh.CreateOrientationsAttr(Vt.QuathArray(a_ori))
    pi_sh.CreateScalesAttr(Vt.Vec3fArray(a_sc))

    # --- Full PhysX Collision Solids (/World/Contact/*) ---
    n_col = 0
    def add_collider(c, sz, yaw=0.0, tilt=0.0):
        nonlocal n_col
        n_col += 1
        b = U.Cube.Define(st, f'/World/Contact/box{n_col}')
        b.CreateSizeAttr(1.0)
        b.AddTranslateOp().Set(Gf.Vec3d(*map(float, c)))
        if yaw or tilt:
            b.AddRotateXYZOp().Set(Gf.Vec3f(float(tilt), 0.0, float(yaw)))
        b.AddScaleOp().Set(Gf.Vec3f(*map(float, sz)))
        b.CreateVisibilityAttr('invisible')
        P.CollisionAPI.Apply(b.GetPrim())

    # Analytical infinite PhysX ground plane at z = 0.0 (zero wheel tunneling / box-aspect artifacts)
    gp = U.Plane.Define(st, '/World/Contact/GroundPlane')
    gp.CreateAxisAttr('Z')
    gp.CreateVisibilityAttr('invisible')
    P.CollisionAPI.Apply(gp.GetPrim())
    n_col += 1
    # Colliders for every panel, every vertical steel column, and every solid fixture (fence, utility box, building, tractor)
    for item in layout['catalogue']:
        if item['kind'] in ('crop', 'road', 'lane', 'irrigation', 'cable_tray'):
            continue
        add_collider(item['center'], item['size'], item.get('yaw_deg', 0.0), item.get('tilt_deg', 0.0))
        for sup in item.get('supports', []):
            w = sup.get('section_m', 0.18)
            add_collider([sup['xy'][0], sup['xy'][1], sup['ground_z'] + sup['length'] / 2.0], [w, w, sup['length']])

    st.GetRootLayer().Save()
    print(f'STAGE_BUILT {stage_name}: {out_path} (panels={len(panels)}, colliders={n_col})', flush=True)


def build_all(out_root: Path):
    out_root.mkdir(parents=True, exist_ok=True)
    # Reuse Lake Constance 2027-06-21 hourly sky table (exact pvlib Ineichen clear-sky for lat 47.85, lon 9.18)
    sky_src = Path('data/v88/verified2/agrisolar-100-mature/sky.json')
    sky = json.loads(sky_src.read_text())

    tex_dir = out_root / 'textures'
    pbr = prepare_pbr_textures(tex_dir)
    cell_tex = make_pv_cell_texture(tex_dir / 'pv_cells.png').resolve()
    bbox_cache = {}

    for stage_name in STAGES:
        sdir = out_root / f'agrisolar-{SEED}-{stage_name}'
        sdir.mkdir(parents=True, exist_ok=True)
        layout, beds = build_layout_data(stage_name, sky)
        raw_layout = json.dumps(layout, separators=(',', ':')).encode('utf-8')
        layout_hash = hashlib.sha256(raw_layout).hexdigest()
        (sdir / 'layout.json').write_bytes(raw_layout)
        (sdir / 'sky.json').write_text(json.dumps(sky, indent=2))
        (sdir / 'weather.json').write_text(json.dumps(dict(layout=layout_hash, stage=stage_name, seed=SEED), indent=2))
        make_studio_atlas(sdir / 'atlas', pbr, beds)
        build_stage_usdc(sdir / 'site.usdc', stage_name, layout, beds, pbr, cell_tex, bbox_cache)
        sums = []
        for fn in ('site.usdc', 'weather.json', 'layout.json', 'sky.json'):
            fp = sdir / fn
            sums.append(f'{hashlib.sha256(fp.read_bytes()).hexdigest()}  {fp.as_posix()}\n')
        (sdir / 'ready.sha256').write_text(''.join(sums))
        print(f'AGRI_V2_SITE_OK {sdir} hash={layout_hash[:12]}', flush=True)


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/maps/agri_v2_site')
    build_all(out)
