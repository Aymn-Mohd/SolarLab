"""Render Isaac Sim 5.1 RTX beauty stills (ground, rover, overview, wide, sunset HDRI) and a short rover drive MP4
for the rebuilt Agrisolar v2 map (`data/maps/rc2/SolarLab-Maps.usda`).

Usage:
  flock .local/gpu.lock env PYTHONPATH=. \
    $HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh -u \
    maps/render_agri_v2.py data/maps/rc2/SolarLab-Maps.usda runs/maps/agri_v2_renders
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import traceback
from pathlib import Path

import numpy as np
from PIL import Image
from isaacsim import SimulationApp

p = argparse.ArgumentParser()
p.add_argument('stage', type=Path)
p.add_argument('out', type=Path)
p.add_argument('--inputs', default='data/maps/rc2/inputs.json')
p.add_argument('--frames', type=int, default=150, help='Rover drive video frames (15 fps -> 10 s)')
args = p.parse_args()
args.out.mkdir(parents=True, exist_ok=True)

app = SimulationApp(dict(
    headless=True, width=1280, height=720, multi_gpu=False,
    renderer='RaytracedLighting', anti_aliasing=2,
))

import carb
import omni.replicator.core as rep
import omni.usd
from pxr import Gf, UsdGeom as U

from maps.native import Native
from maps.routes import Route
from v86.ground import rover as load_rover


def look_at_matrix(eye, target, up=(0.0, 0.0, 1.0)):
    eye = np.asarray(eye, float)
    target = np.asarray(target, float)
    up = np.asarray(up, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    # USD camera looks down -Z, +X right, +Y up
    M = np.eye(4)
    M[:3, 0] = r
    M[:3, 1] = u
    M[:3, 2] = -f
    M[:3, 3] = eye
    return Gf.Matrix4d(M.T.tolist())


def run():
    ctx = omni.usd.get_context()
    assert ctx.open_stage(str(args.stage.resolve()))
    for _ in range(12):
        app.update()
    st = ctx.get_stage()
    st.SetEditTarget(st.GetSessionLayer())
    world = st.GetPrimAtPath('/World')
    world.GetVariantSet('map').SetVariantSelection('agri')
    for _ in range(12):
        app.update()
    carb.settings.get_settings().set('/rtx/post/histogram/enabled', False)

    route = Route('agri')
    move = load_rover(st)

    cam = U.Camera.Define(st, '/World/BeautyCam')
    cam.CreateFocalLengthAttr(18.0)
    cam.CreateHorizontalApertureAttr(24.0)
    cam.CreateVerticalApertureAttr(13.5)
    cam.CreateClippingRangeAttr((0.05, 2000.0))
    cam_op = cam.AddTransformOp()

    rp_hi = rep.create.render_product('/World/BeautyCam', (1280, 720))
    rgb_hi = rep.AnnotatorRegistry.get_annotator('rgb')
    rgb_hi.attach(rp_hi)

    def shoot(name, eye, target, focal=18.0, subframes=16):
        cam.GetFocalLengthAttr().Set(float(focal))
        cam_op.Set(look_at_matrix(eye, target))
        for _ in range(12):
            rep.orchestrator.step(rt_subframes=subframes, delta_time=0, pause_timeline=True)
        img = rgb_hi.get_data()[:, :, :3].copy()
        out_p = args.out / f'{name}.png'
        Image.fromarray(img).save(out_p)
        print('SHOT', out_p, 'mean=', round(float(img.mean()), 1), flush=True)

    # --- Daytime beauty stills (hour=12, farm_field_4k.exr) ---
    w_day = Native(st, 'agri', route.site, argparse.Namespace(
        weather='clean', inputs=args.inputs, out=None, hour=12, cloud=0.0, wind=0.18, aod=0.05, rain=0.0,
    ))
    A_rover = route.pose(26.0)
    move(A_rover, 26.0)

    # 1. Ground corridor view looking east down Corridor 0 (crops, furrows, grass lane, overhead PV, steel portal trusses)
    shoot('agri_v2_ground', eye=(-1.5, 6.0, 1.55), target=(18.0, 6.2, 2.2), focal=16.0)
    # 2. Rover chase close-up & tight 3/4 front-side close-up of UGV Ratel X inside Corridor 0
    rx, ry = float(A_rover[0, 3]), float(A_rover[1, 3])
    shoot('agri_v2_rover', eye=(rx - 3.6, ry - 1.5, 1.65), target=(rx + 4.5, ry + 0.2, 1.25), focal=20.0)
    shoot('agri_v2_rover_closeup', eye=(rx + 1.85, ry - 1.55, 0.92), target=(rx, ry, 0.36), focal=26.0)
    # 2b. Exact forward RGB-D camera view (T_BASE_CAM = [0.35, 0, 0.62]) to confirm zero Ratel X self-occlusion
    shoot('agri_v2_cam_view', eye=(rx + 0.35, ry, 0.62), target=(rx + 12.0, ry, 0.62), focal=14.4)
    # 3. Elevated 3/4 overview of entire 5-row park + farmyard (barn, silos, tractor, windpump, fence)
    shoot('agri_v2_overview', eye=(-32.0, -30.0, 26.0), target=(10.0, 24.0, 2.5), focal=19.0)
    # 4. Wide landscape view from southwest yard (tractor, tool shed, iron gate, elevated PV rows, rolling meadow)
    shoot('agri_v2_wide', eye=(-26.0, -24.0, 6.5), target=(8.0, 20.0, 3.2), focal=16.0)
    w_day.close()

    # --- Quick visual check of UGV Ratel X on Sand and Europe (clean stage reload per variant) ---
    rgb_hi.detach(rp_hi)
    rp_hi.destroy()
    for other_map, d_chk in [('sand', 20.0), ('europe', 24.0)]:
        assert ctx.open_stage(str(args.stage.resolve()))
        st_o = ctx.get_stage()
        st_o.SetEditTarget(st_o.GetSessionLayer())
        st_o.GetPrimAtPath('/World').GetVariantSet('map').SetVariantSelection(other_map)
        for _ in range(12):
            app.update()
        carb.settings.get_settings().set('/rtx/post/histogram/enabled', False)
        r_oth = Route(other_map)
        mv_o = load_rover(st_o)
        w_oth = Native(st_o, other_map, r_oth.site, argparse.Namespace(
            weather='clean', inputs=args.inputs, out=None, hour=12, cloud=0.0, wind=0.18, aod=0.05, rain=0.0,
        ))
        Ao = r_oth.pose(d_chk)
        mv_o(Ao, d_chk)
        cam_o = U.Camera.Define(st_o, '/World/BeautyCam')
        cam_o.CreateFocalLengthAttr(24.0)
        cam_o.CreateHorizontalApertureAttr(24.0)
        cam_o.CreateVerticalApertureAttr(13.5)
        cam_o.CreateClippingRangeAttr((0.05, 2000.0))
        cam_o_op = cam_o.AddTransformOp()
        rp_o = rep.create.render_product('/World/BeautyCam', (1280, 720))
        rgb_o = rep.AnnotatorRegistry.get_annotator('rgb')
        rgb_o.attach(rp_o)
        pos_o = Ao[:3, 3]; fwd_o = Ao[:3, 0]; right_o = -Ao[:3, 1]
        eye_o = pos_o + fwd_o * 2.1 + right_o * 1.5 + np.array([0.0, 0.0, 0.95])
        tgt_o = pos_o + np.array([0.0, 0.0, 0.36])
        cam_o_op.Set(look_at_matrix(eye_o, tgt_o))
        for _ in range(12):
            rep.orchestrator.step(rt_subframes=16, delta_time=0, pause_timeline=True)
        img_o = rgb_o.get_data()[:, :, :3].copy()
        Image.fromarray(img_o).save(args.out / f'{other_map}_rover_ratel.png')
        print('SHOT', args.out / f'{other_map}_rover_ratel.png', 'mean=', round(float(img_o.mean()), 1), flush=True)
        rgb_o.detach(rp_o); rp_o.destroy(); w_oth.close()

    # Re-open clean Agrisolar v2 for sunset still and rover drive video
    assert ctx.open_stage(str(args.stage.resolve()))
    st = ctx.get_stage()
    st.SetEditTarget(st.GetSessionLayer())
    st.GetPrimAtPath('/World').GetVariantSet('map').SetVariantSelection('agri')
    for _ in range(12):
        app.update()
    carb.settings.get_settings().set('/rtx/post/histogram/enabled', False)
    move = load_rover(st)
    cam = U.Camera.Define(st, '/World/BeautyCam')
    cam.CreateFocalLengthAttr(18.0)
    cam.CreateHorizontalApertureAttr(24.0)
    cam.CreateVerticalApertureAttr(13.5)
    cam.CreateClippingRangeAttr((0.05, 2000.0))
    cam_op = cam.AddTransformOp()
    rp_hi = rep.create.render_product('/World/BeautyCam', (1280, 720))
    rgb_hi = rep.AnnotatorRegistry.get_annotator('rgb')
    rgb_hi.attach(rp_hi)
    move(A_rover, 26.0)

    # --- Sunset HDRI beauty still (hour=17, sunset_meadow_path_4k.exr) ---
    w_sun = Native(st, 'agri', route.site, argparse.Namespace(
        weather='clean', inputs=args.inputs, out=None, hour=17, cloud=0.0, wind=0.18, aod=0.05, rain=0.0,
    ))
    shoot('agri_v2_sunset', eye=(-4.0, 18.0, 2.4), target=(22.0, 19.5, 3.0), focal=16.0)
    w_sun.close()

    # --- Short rover drive video (150 frames @ 15 FPS = 10 s, 960x540) ---
    w_vid = Native(st, 'agri', route.site, argparse.Namespace(
        weather='clean', inputs=args.inputs, out=None, hour=12, cloud=0.0, wind=0.18, aod=0.05, rain=0.0,
    ))
    vdir = args.out / 'video_frames'
    vdir.mkdir(exist_ok=True)
    cam.GetFocalLengthAttr().Set(18.0)
    d_grid = np.linspace(14.0, 66.0, args.frames)  # Drives full Corridor 0, turns east headland, enters Corridor 1
    for i, d_cur in enumerate(d_grid):
        A = route.pose(float(d_cur))
        move(A, float(d_cur))
        fwd = A[:3, 0]
        right = -A[:3, 1]
        pos = A[:3, 3]
        eye = pos - fwd * 3.8 + right * 0.9 + np.array([0.0, 0.0, 1.85])
        tgt = pos + fwd * 4.0 + np.array([0.0, 0.0, 0.95])
        cam_op.Set(look_at_matrix(eye, tgt))
        rep.orchestrator.step(rt_subframes=4 if i == 0 else 2, delta_time=0, pause_timeline=True)
        img = rgb_hi.get_data()[:, :, :3].copy()
        im_s = Image.fromarray(img).resize((960, 540), Image.Resampling.LANCZOS)
        im_s.save(vdir / f'f_{i:04d}.png', compress_level=1)
        if i % 30 == 0:
            print(f'VIDEO_FRAME {i}/{args.frames} d={d_cur:.1f}m', flush=True)
    w_vid.close()

    mp4 = args.out / 'agri_v2_drive.mp4'
    import shutil
    ff = shutil.which('ffmpeg') or '/usr/bin/ffmpeg'
    if Path(ff).exists():
        subprocess.run([
            ff, '-y', '-framerate', '15', '-i', str(vdir / 'f_%04d.png'),
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart', str(mp4),
        ], check=True)
    else:
        import cv2
        wr = cv2.VideoWriter(str(mp4), cv2.VideoWriter_fourcc(*'mp4v'), 15.0, (960, 540))
        for i in range(args.frames):
            wr.write(cv2.imread(str(vdir / f'f_{i:04d}.png')))
        wr.release()
    print('RENDER_ALL_OK', mp4, flush=True)


try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stderr.flush()
    os._exit(1)
app.close()
