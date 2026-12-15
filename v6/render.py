import sys,json,time,math,os
from pathlib import Path
import numpy as np
def start(**options):
    global app,U,S,L,Gf,Sdf,omni,rep,carb,Image,stage
    from isaacsim import SimulationApp
    config=dict(headless=True,renderer='RaytracedLighting',multi_gpu=False,width=640,height=480,anti_aliasing=1)
    config.update(options)
    app=SimulationApp(config)
    from pxr import UsdGeom as U,UsdShade as S,UsdLux as L,Gf,Sdf
    import omni.usd,omni.replicator.core as rep,carb
    from PIL import Image
    stage=omni.usd.get_context().get_stage()
    U.SetStageUpAxis(stage,U.Tokens.z);U.SetStageMetersPerUnit(stage,1)
    carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
    return app
def xf(path,xyz,rot=(0,0,0)):
    obj=U.Xform.Define(stage,path)
    return obj.AddTranslateOp(),obj.AddRotateXYZOp()
def box(path,xyz,size,color):
    o=U.Cube.Define(stage,path);o.CreateSizeAttr(1)
    o.AddTranslateOp().Set(xyz);o.AddScaleOp().Set(size);o.CreateDisplayColorAttr([color])
def glass(path,w,l,z,tex,unique=False):
    mesh=U.Mesh.Define(stage,path)
    mesh.CreatePointsAttr([(-w,-l,z),(w,-l,z),(w,l,z),(-w,l,z)])
    mesh.CreateFaceVertexCountsAttr([4]);mesh.CreateFaceVertexIndicesAttr([0,1,2,3]);mesh.CreateSubdivisionSchemeAttr('none')
    T=Sdf.ValueTypeNames
    U.PrimvarsAPI(mesh).CreatePrimvar('st',T.TexCoord2fArray,'vertex').Set([(0,0),(1,0),(1,1),(0,1)])
    root='/World/Mat'+path.split('/')[-2][:None if unique else 4]
    mat=S.Material.Define(stage,root)
    def shader(key,typ):
        o=S.Shader.Define(stage,root+'/'+key);o.CreateIdAttr(typ);return o
    uv=shader('uv','UsdPrimvarReader_float2');uv.CreateInput('varname',T.Token).Set('st')
    img=shader('image','UsdUVTexture');img.CreateInput('file',T.Asset).Set(tex)
    img.CreateInput('st',T.Float2).ConnectToSource(uv.ConnectableAPI(),'result')
    surf=shader('surface','UsdPreviewSurface')
    surf.CreateInput('diffuseColor',T.Color3f).ConnectToSource(img.ConnectableAPI(),'rgb')
    surf.CreateInput('roughness',T.Float).Set(.45)
    mat.CreateSurfaceOutput().ConnectToSource(surf.ConnectableAPI(),'surface')
    S.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)
def render(folder,mode,*,snapshot=None,stage_only=False,sensors_only=False):
    a=snapshot if snapshot is not None else json.loads((folder/'snapshot.json').read_text());f=a['farm'];cam=a['camera'];r=a['robot']
    box('/World/Ground',(6,15,-.06),(100,100,.1),(.32,.25,.16))
    viewer=mode in ('dubai','preview','e1a')
    if viewer:
        sand=S.Material.Define(stage,'/World/Sand')
        shader=S.Shader.Define(stage,'/World/Sand/surface')
        shader.CreateIdAttr('UsdPreviewSurface')
        T=Sdf.ValueTypeNames
        shader.CreateInput('diffuseColor',T.Color3f).Set((.46,.32,.18))
        shader.CreateInput('roughness',T.Float).Set(.94)
        shader.CreateInput('useSpecularWorkflow',T.Int).Set(1)
        shader.CreateInput('specularColor',T.Color3f).Set((.006,.006,.006))
        sand.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),'surface')
        S.MaterialBindingAPI.Apply(stage.GetPrimAtPath('/World/Ground')).Bind(sand)
    for key,(x,y,z,yaw,tilt) in a['panels'].items():
        path='/World/'+key;tr,rot=xf(path,None);tr.Set((x,y,z));rot.Set((tilt,0,yaw))
        w,l,t=[f[k+'_m'] for k in ('width','length','thickness')]
        box(path+'/frame',(0,0,0),(w,l,t),(.48,.5,.51))
        glass(path+'/glass',w/2-.02,l/2-.02,t/2+.002,a['materials'][key] if viewer else a['states'][int(key[1:4])]['texture'],viewer)
        box('/World/leg'+key,(x,y,z/2),(.07,.07,z),(.25,.26,.27))
    light=L.DistantLight.Define(stage,'/World/Sun');s=a['states'][0]
    light.CreateIntensityAttr(float(s['dni'])*3);light.CreateAngleAttr(.53)
    sunrot=light.AddRotateXYZOp();sunrot.Set((90-s['elevation'],0,180-s['azimuth']))
    sky=L.DomeLight.Define(stage,'/World/Sky').CreateIntensityAttr(float(s['dhi'])*2)
    if viewer:
        dome=L.DomeLight.Get(stage,'/World/Sky')
        dome.CreateTextureFileAttr(Sdf.AssetPath(a['sky_file']))
        dome.CreateTextureFormatAttr(L.Tokens.latlong)
        dome.AddRotateZOp().Set(180)
    tr,rot=xf('/World/Rover',None)
    box('/World/Rover/body',(0,0,.23),(r['length_m'],r['width_m']*.8,.2),(.65,.24,.04))
    box('/World/Rover/mast',(0,0,.42),(.04,.04,.3),(.1,.1,.1))
    for i in range(4):
        o=U.Cylinder.Define(stage,'/World/Rover/w'+str(i));o.CreateAxisAttr('Y');o.CreateRadiusAttr(.13);o.CreateHeightAttr(.08);o.CreateDisplayColorAttr([(.02,.02,.02)])
        o.AddTranslateOp().Set(((1 if i%2 else -1)*r['length_m']*.31,(1 if i<2 else -1)*(r['width_m']/2-.04),.13))
    camera=U.Camera.Define(stage,'/World/Rover/cam')
    campos=camera.AddTranslateOp();campos.Set((0,0,cam['height']));mount=camera.AddRotateXYZOp()
    camera.CreateHorizontalApertureAttr(20);camera.CreateFocalLengthAttr(10/math.tan(math.radians(cam['hfov']/2)))
    camera.CreateClippingRangeAttr((.05,200))
    if stage_only:return tr,rot,mount
    rp=rep.create.render_product(str(camera.GetPath()),(cam['width'],cam['height_px']))
    ann=[rep.AnnotatorRegistry.get_annotator(k) for k in ['rgb','distance_to_camera','instance_id_segmentation']]
    for obj in ann:obj.attach(rp)
    for _ in range(12):app.update()
    if sensors_only:return tr,rot,mount,sunrot,light,sky,ann
    for folder in [folder]+list(map(Path,sys.argv[3:])):
        a=json.loads((folder/'snapshot.json').read_text())
        s=a['states'][0]
        sunrot.Set((90-s['elevation'],0,180-s['azimuth']))
        light.GetIntensityAttr().Set(s['dni']*3);sky.Set(s['dhi']*2)
        if viewer:
            for key,file in a['materials'].items():
                stage.GetPrimAtPath('/World/Mat'+key+'/image').GetAttribute('inputs:file').Set(Sdf.AssetPath(file))
        for state in ([] if viewer else a['states']):
            stage.GetPrimAtPath('/World/Matr%03d/image'%state['row']).GetAttribute('inputs:file').Set(Sdf.AssetPath(state['texture']))
        for key,(x,y,z,yaw,tilt) in a['panels'].items():
            prim=stage.GetPrimAtPath('/World/'+key)
            prim.GetAttribute('xformOp:translate').Set((x,y,z))
            prim.GetAttribute('xformOp:rotateXYZ').Set((tilt,0,yaw))
            leg=stage.GetPrimAtPath('/World/leg'+key)
            leg.GetAttribute('xformOp:translate').Set((x,y,z/2))
            leg.GetAttribute('xformOp:scale').Set((.07,.07,z))
        if mode=='e1a' and 'surface' in a['case']:
            wet=a['case']['surface']['wet']
            shader.GetInput('roughness').Set(.94-.58*wet)
            shader.GetInput('diffuseColor').Set(tuple(v*(1-.32*wet) for v in (.46,.32,.18)))
            shader.GetInput('specularColor').Set((.006+.07*wet,)*3)
        if mode=='e1a' and 'landmarks' in a['case']:
            for row in range(1,6):
                x=1.3+(row*7+a['case']['seed'])%11
                y=row*a['case']['pitch']-1.38
                for n,(dx,z,size,col) in enumerate([
                    (0,.79,(.82,.36,1.58),(.64,.63,.59)),(0,1.22,(.49,.39,.24),(.045,.06,.06)),
                    (.7,.94,(.42,.25,.6),(.71,.7,.69)),(.7,.33,(.08,.09,.66),(.15,.15,.15)),
                    (0,1.61,(.92,.48,.06),(.28,.28,.29))]):
                    path=f'/World/Cabinet{row}_{n}'
                    if not stage.GetPrimAtPath(path):box(path,(x+dx,y,z),size,col)
                    prim=stage.GetPrimAtPath(path)
                    prim.GetAttribute('xformOp:translate').Set((x+dx,y,z))
                    U.Imageable(prim).CreateVisibilityAttr().Set('inherited' if a['case']['landmarks'] else 'invisible')
        shadow=folder.name=='shadow'
        if shadow:
            box('/World/Post',(-10,-10,.5),(.09,.09,1),(.1,.1,.1))
            sunrot.Set((60,0,45));sky.Set(50)
        indices=range(len(a['poses'])) if mode=='full' else ([8,12] if mode=='smoke' else range(20) if folder.name=='repeat' else [8])
        if mode=='sample':indices=[i for i,v in enumerate(a['poses']) if v[3]>=0 and i%3==0]
        if viewer:
            indices=[8] if folder.name=='sweep0' or mode=='preview' else range(0,len(a['poses']),4)
        if mode=='e1a':indices=range(len(a['poses']))
        start=time.monotonic()
        for i in indices:
            x,y,heading,corr,sec=a['poses'][i];tr.Set((x,y,0));rot.Set((0,0,heading));mount.Set((90+cam['pitch'],0,-heading))
            if shadow:
                tr.Set((-20,-20,0));rot.Set((0,0,0));campos.Set((10,10,4));mount.Set((0,0,0))
            if i==indices[0]:
                for _ in range(6):rep.orchestrator.step(rt_subframes=4,delta_time=0,pause_timeline=True)
            for _ in range(2):rep.orchestrator.step(rt_subframes=3,delta_time=0,pause_timeline=True)
            rgb,depth,ids=[obj.get_data() for obj in ann]
            print('FRAME',i,rgb.shape,depth.shape,str(ids['info'])[:220],flush=True)
            base=str(folder/f'{i:04}')
            Image.fromarray(rgb[:,:,:3]).save(base+'.png')
            np.save(base+'.depth.npy',depth.astype('f'));np.save(base+'.mask.npy',ids['data'].reshape(rgb.shape[:2]))
            Path(base+'.json').write_text(json.dumps(dict(ids=ids['info']['idToLabels'],pose=a['poses'][i],elapsed=time.monotonic()-start)))
        if mode=='preview':continue
        (folder/'render.tmp').write_text(json.dumps(dict(count=len(indices),seconds=time.monotonic()-start)))
        (folder/'render.tmp').replace(folder/'render.json')
if __name__=='__main__':
    start()
    try:render(Path(sys.argv[1]),sys.argv[2])
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stdout.flush();sys.stderr.flush();os._exit(1)
    app.close()
