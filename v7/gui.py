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
src=src.split('    rp=rep.create.render_product(')[0].replace('headless=True','headless=check').replace('width=640,height=480','width=1280,height=800')
src=src.replace("a=json.loads((folder/'snapshot.json').read_text())","a=scene")
scene=a
exec(compile(src+'    return tr,rot,mount\n','v6-stage','exec'))
try:
    tr,rot,mount=render(folder,'e1a')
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
        app.update();frames+=1
        if frames==20:
            print('STAGE_READY 72 modules, moving rover, viewport',viewport.camera_path,flush=True)
            if check:break
finally:app.close()
