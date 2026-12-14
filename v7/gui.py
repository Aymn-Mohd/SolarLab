"""Opt-in Kit viewport. Reuse only the stage builder and stop before capture setup."""
from pathlib import Path
import os,json
root=Path(__file__).resolve().parents[1]
folder=root/'data/v6/paired/live'
a=json.loads((folder/'snapshot.json').read_text())
a['materials']={k:str(folder/Path(p).name) for k,p in a['materials'].items()}
a['sky_file']=str(root/'assets/diffuse.exr')
assert a['seed']==100 and all(Path(p).exists() for p in a['materials'].values())
check=os.environ.get('SL_GUI_CHECK','1')=='1'
src=(root/'v6/render.py').read_text()
assert src.count('    rp=rep.create.render_product(')==1
src=src.split('    rp=rep.create.render_product(')[0].replace('headless=True','headless=check').replace('width=640,height=480','width=960,height=540,window_width=1280,window_height=800,sync_loads=check')
src=src.replace("a=json.loads((folder/'snapshot.json').read_text())","a=scene")
scene=a
exec(compile(src+'    return tr,rot,mount\n','v6-stage','exec'))
try:
    tr,rot,mount=render(folder,'e1a')
    # Isaac imports the original robot at a top-level path. This viewer replays
    # poses, so keep its joint definitions but do not solve absent inertias.
    import omni.kit.commands
    from pxr import UsdPhysics, Usd
    ok, cfg=omni.kit.commands.execute("URDFCreateImportConfig")
    if not ok: raise RuntimeError("Isaac URDF extension is unavailable")
    cfg.merge_fixed_joints=False
    cfg.fix_base=False
    cfg.import_inertia_tensor=False
    cfg.distance_scale=1.0
    ok, path=omni.kit.commands.execute("URDFParseAndImportFile",
        urdf_path=str(root/'twin/rover.urdf'), import_config=cfg)
    if not ok or not path: raise RuntimeError("SolarLab URDF import failed")
    robot=stage.GetPrimAtPath(path)
    # Isaac 5.1 writes scaled extents on the unit cube even though its parent
    # already carries the URDF scale. Use local bounds for viewport culling.
    for shape in stage.TraverseAll():
        if shape.GetPath().HasPrefix('/visuals/base_link') and shape.IsA(U.Cube):
            half=U.Cube(shape).GetSizeAttr().Get()/2
            U.Cube(shape).CreateExtentAttr().Set([Gf.Vec3f(-half),Gf.Vec3f(half)])
    wheels=[]
    for prim in Usd.PrimRange(robot):
        if prim.IsA(UsdPhysics.Joint):
            UsdPhysics.Joint(prim).CreateJointEnabledAttr(False)
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            prim.RemoveAPI(UsdPhysics.ArticulationRootAPI)
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            UsdPhysics.RigidBodyAPI(prim).CreateRigidBodyEnabledAttr(False)
        if prim.GetName().startswith("wheel_link_"):
            wheels.append(prim)
    if len(wheels)!=4: raise RuntimeError("Expected four imported wheel links")
    # Ground the camera at the URDF mount; keep the original inspection view.
    camera_link=stage.GetPrimAtPath(path+"/camera_link")
    sensor=U.Xformable(camera_link).ComputeLocalToWorldTransform(0).ExtractTranslation()
    stage.GetPrimAtPath('/World/Rover/cam').GetAttribute('xformOp:translate').Set(sensor)
    for part in ['body','mast','w0','w1','w2','w3']:
        stage.RemovePrim('/World/Rover/'+part)
    pose=U.Xformable(robot)
    drive=pose.AddTranslateOp(opSuffix='route')
    heading=pose.AddRotateZOp(opSuffix='route')
    print('URDF_READY',path,'4 wheels, camera',sensor,flush=True)
    from isaacsim.core.utils.viewports import set_camera_view
    from omni.kit.viewport.utility import get_active_viewport
    import omni.timeline
    viewport=get_active_viewport()
    set_camera_view(eye=[19.,-6.,10.],target=[6.,9.,0.8])
    timeline=omni.timeline.get_timeline_interface()
    timeline.play()
    pts=[[-2 if j%2 else 15.828,3+6*j] for j in range(5)]
    route=[[1,3]]
    for j,p in enumerate(pts):
        if j:route.append([route[-1][0],p[1]])
        route.append(p)
    points=np.array(route,float);lens=np.linalg.norm(np.diff(points,axis=0),axis=1)
    t=0.;last=time.monotonic();frames=0
    assert stage.GetPrimAtPath('/World/Rover/cam') and stage.GetPrimAtPath('/World/r005_p011/glass')
    while app.is_running():
        now=time.monotonic()
        if timeline.is_playing():t+=min(.1,now-last)
        last=now;dist=min(t*.4,lens.sum()-1e-7)
        i=int(np.searchsorted(lens.cumsum(),dist))
        vec=points[i+1]-points[i]
        x,y=points[i]+vec*(dist-lens[:i].sum())/lens[i]
        yaw=math.degrees(math.atan2(vec[1],vec[0]))
        tr.Set((float(x),float(y),0.));rot.Set((0.,0.,yaw));mount.Set((110.,0.,-yaw))
        drive.Set((float(x),float(y),0.));heading.Set(yaw)
        app.update();frames+=1
        if frames==20:
            bounds=U.BBoxCache(Usd.TimeCode.Default(),[U.Tokens.default_,U.Tokens.render]).ComputeWorldBound(robot).ComputeAlignedRange()
            print('URDF_BOUNDS',bounds,flush=True)
            if bounds.IsEmpty() or not np.allclose(bounds.GetSize(),[.7,.57,.34],atol=.001):
                raise RuntimeError('Unexpected four-wheel rover geometry')
            if os.getenv('SL_GUI_TEST')=='1' and not check:
                set_camera_view(eye=[x+1.5,y-1.2,1.1],target=[x,y,.2])
        if frames==360 and os.getenv('SL_GUI_TEST')=='1':
            print('WINDOW_TEST_OK',frames, 'frames, x=',x,flush=True)
            break
        if frames==20:
            print('STAGE_READY 72 modules, moving rover, viewport',viewport.camera_path,flush=True)
            if check:break
finally:app.close()
