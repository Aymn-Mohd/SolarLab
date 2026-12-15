"""Render Isaac Sim 5.1 RTX beauty stills and a 10 s rover drive video on the rebuilt Al Maktoum Desert v2 map."""
from __future__ import annotations

import argparse
import os
import shutil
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
p.add_argument('--inputs', default='data/maps/rc3/inputs.json')
p.add_argument('--frames', type=int, default=150)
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


def look_at(eye, target, up=(0.0, 0.0, 1.0)):
    eye = np.asarray(eye, float)
    target = np.asarray(target, float)
    up = np.asarray(up, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    M = np.eye(4)
    M[:3, 0] = r; M[:3, 1] = u; M[:3, 2] = -f; M[:3, 3] = eye
    return Gf.Matrix4d(M.T.tolist())


def run():
    ctx = omni.usd.get_context()
    assert ctx.open_stage(str(args.stage.resolve()))
    st = ctx.get_stage()
    st.SetEditTarget(st.GetSessionLayer())
    st.GetPrimAtPath('/World').GetVariantSet('map').SetVariantSelection('sand')
    for _ in range(12):
        app.update()
    carb.settings.get_settings().set('/rtx/post/histogram/enabled', False)

    route = Route('sand')
    move = load_rover(st)

    cam = U.Camera.Define(st, '/World/BeautyCam')
    cam.CreateFocalLengthAttr(18.0)
    cam.CreateHorizontalApertureAttr(24.0)
    cam.CreateVerticalApertureAttr(13.5)
    cam.CreateClippingRangeAttr((0.05, 2500.0))
    cam_op = cam.AddTransformOp()

    rp = rep.create.render_product('/World/BeautyCam', (1280, 720))
    rgb = rep.AnnotatorRegistry.get_annotator('rgb')
    rgb.attach(rp)

    def shoot(name, eye, target, focal=18.0, subframes=16):
        cam.GetFocalLengthAttr().Set(float(focal))
        cam_op.Set(look_at(eye, target))
        for _ in range(12):
            rep.orchestrator.step(rt_subframes=subframes, delta_time=0, pause_timeline=True)
        img = rgb.get_data()[:, :, :3].copy()
        out_p = args.out / f'{name}.png'
        Image.fromarray(img).save(out_p)
        print('SHOT', out_p, 'mean=', round(float(img.mean()), 1), flush=True)

    w_day = Native(st, 'sand', route.site, argparse.Namespace(
        weather='clean', inputs=args.inputs, out=None, hour=12, cloud=0.0, wind=0.18, aod=0.05, rain=0.0,
    ))
    A_rov = route.pose(24.0)  # Inside Corridor 0 (between South Tier Row 0 & Row 1)
    move(A_rov, 24.0)
    rx, ry, rz = float(A_rov[0, 3]), float(A_rov[1, 3]), float(A_rov[2, 3])

    # 1. Ground corridor view looking east down Corridor 0 (4K desert sand, south-facing dark monocrystalline panels)
    shoot('desert_v2_ground', eye=(1.5, 9.1, float(route.site.height(1.5, 9.1)) + 1.45), target=(28.0, 9.1, 1.3), focal=16.0)
    # 2. UGV Ratel X chase & 3/4 close-up in Corridor 0
    shoot('desert_v2_rover', eye=(rx - 3.6, ry - 1.5, rz + 1.55), target=(rx + 4.5, ry + 0.1, rz + 0.9), focal=20.0)
    shoot('desert_v2_rover_closeup', eye=(rx + 1.85, ry - 1.45, rz + 0.92), target=(rx, ry, rz + 0.36), focal=26.0)
    # 3. Exact forward RGB-D camera view to verify zero Ratel X occlusion
    shoot('desert_v2_cam_view', eye=(rx + 0.35, ry, rz + 0.62), target=(rx + 14.0, ry, rz + 0.62), focal=14.4)
    # 4. South Asphalt Service Avenue + DEWA Inverter Station Skids + Multi-block PV rows
    gz_a = float(route.site.height(-2.0, 24.6))
    shoot('desert_v2_avenue', eye=(-2.0, 24.6, gz_a + 2.2), target=(34.0, 22.8, gz_a + 1.3), focal=16.0)
    # 5. Elevated 3/4 overview of entire 3x3-block Al Maktoum park (dual asphalt avenues, 6 inverter skids, west compound, 576 modules)
    shoot('desert_v2_overview', eye=(-44.0, -34.0, 48.0), target=(26.0, 44.0, 1.5), focal=20.0)
    # 6. Wide Arabian desert landscape view from SE looking NW across full park, dunes, north scrub hedge & west DEWA compound
    shoot('desert_v2_wide', eye=(104.0, -28.0, 32.0), target=(22.0, 46.0, 1.5), focal=18.0)

    # 7. Short 10 s rover drive video (150 frames @ 15 FPS = 10 s, 960x540):
    # Drives east along Corridor 0, turns north on Central-East cross-lane across South Asphalt Avenue past inverter skid, enters Central Block Corridor 1
    vdir = args.out / 'video_frames'
    vdir.mkdir(exist_ok=True)
    cam.GetFocalLengthAttr().Set(18.0)
    d_grid = np.linspace(32.0, 96.0, args.frames)
    for i, d_cur in enumerate(d_grid):
        A = route.pose(float(d_cur))
        move(A, float(d_cur))
        pos = A[:3, 3]; fwd = A[:3, 0]; right = -A[:3, 1]
        eye = pos - fwd * 3.8 + right * 0.9 + np.array([0.0, 0.0, 1.85])
        tgt = pos + fwd * 4.2 + np.array([0.0, 0.0, 0.90])
        cam_op.Set(look_at(eye, tgt))
        rep.orchestrator.step(rt_subframes=4 if i == 0 else 2, delta_time=0, pause_timeline=True)
        img = rgb.get_data()[:, :, :3].copy()
        Image.fromarray(img).resize((960, 540), Image.Resampling.LANCZOS).save(vdir / f'f_{i:04d}.png', compress_level=1)
        if i % 30 == 0:
            print(f'VIDEO_FRAME {i}/{args.frames} d={d_cur:.1f}m', flush=True)
    w_day.close()

    mp4 = args.out / 'desert_v2_drive.mp4'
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
    print('DESERT_V2_RENDER_ALL_OK', mp4, flush=True)


try:
    run()
except BaseException:
    traceback.print_exc()
    sys.stderr.flush()
    os._exit(1)
app.close()
