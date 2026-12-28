"""Headless RTX studio turntable for the Kestrel."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from maps.config_schema import load_config


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',default='configs/solarlab_drone.yaml')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--views',nargs='+')
    args=parser.parse_args()
    cfg=load_config(args.config).robot
    args.out.mkdir(parents=True,exist_ok=True)
    from isaacsim import SimulationApp
    app=SimulationApp(dict(headless=True,width=1920,height=1080,multi_gpu=False,
                           renderer='PathTracing',samples_per_pixel_per_frame=4,
                           max_bounces=5,denoiser=True))
    try:
        import omni.usd
        import omni.replicator.core as rep
        import numpy as np
        from PIL import Image
        from pxr import Gf,UsdGeom,UsdLux
        from maps.drone.airframe import spawn,hubs
        ctx=omni.usd.get_context()
        ctx.new_stage()
        stage=ctx.get_stage()
        UsdGeom.SetStageMetersPerUnit(stage,1.)
        UsdGeom.SetStageUpAxis(stage,'Z')
        root='/World/Kestrel'
        UsdGeom.Xform.Define(stage,root)
        spawn(stage,root,cfg,args.out/'textures')
        sky=UsdLux.DomeLight.Define(stage,'/World/Sky')
        sky.CreateIntensityAttr(650.)
        sky.CreateColorAttr((.92,.95,1.))
        for i,pos in enumerate([(0.45,-.45,.65),(-.35,.4,.5),(.3,.2,-.48)]):
            lamp=UsdLux.RectLight.Define(stage,f'/World/Light{i}')
            lamp.CreateWidthAttr(.5)
            lamp.CreateHeightAttr(.28)
            lamp.CreateIntensityAttr([9000.,11000.,3500.][i])
            lamp.AddTransformOp().Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*pos),Gf.Vec3d(0),Gf.Vec3d(0,0,1)).GetInverse())
        floor=UsdGeom.Cube.Define(stage,'/World/Floor')
        floor.CreateSizeAttr(1.)
        floor.AddTranslateOp().Set((0.,0.,-.062))
        floor.AddScaleOp().Set((100.,100.,.01))
        floor.CreateDisplayColorAttr([(.67,.68,.7)])
        cam=UsdGeom.Camera.Define(stage,'/World/Studio')
        cam.CreateClippingRangeAttr((.001,100.))
        cam.CreateHorizontalApertureAttr(36.)
        cam.CreateFocalLengthAttr(58.)
        pose=cam.AddTransformOp()
        rp=rep.create.render_product(str(cam.GetPath()),(1920,1080))
        rgb=rep.AnnotatorRegistry.get_annotator('rgb')
        rgb.attach([rp])
        hub=hubs(cfg)['front_right']
        center=(0,0,.04)
        views=dict(front=((.87,-.63,.36),center),rear=((-.72,.62,.42),center),
                   side=((0,-1.02,.18),center),top=((0,0,1.31),center),
                   underside=((.58,-.69,-1.03),center),
                   motor=((.116,-.097,.062),hub),
                   camera=((.214,-.09,-.052),(.1,0,-.01)),
                   lidar=((.135,-.15,.068),getattr(getattr(cfg.sensors,'lidar',None),'xyz',(0,0,.115))))
        selected=args.views or list(views)
        for name,(delta,target) in views.items():
            if name not in selected:
                continue
            if name in ('underside','camera'):
                floor.MakeInvisible()
            else:
                floor.MakeVisible()
            at=Gf.Vec3d(*target)
            up=Gf.Vec3d(1,0,0) if name=='top' else Gf.Vec3d(0,0,1)
            pose.Set(Gf.Matrix4d().SetLookAt(at+Gf.Vec3d(*delta),at,up).GetInverse())
            for _ in range(6):
                app.update()
            rep.orchestrator.step(rt_subframes=16,pause_timeline=True)
            frame=np.asarray(rgb.get_data())
            Image.fromarray(frame[:,:,:3]).save(args.out/(name+'.png'))
            print('Saved',name,frame.shape,flush=True)
        rgb.detach([rp.path])
        rp.destroy()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__=='__main__':
    main()
