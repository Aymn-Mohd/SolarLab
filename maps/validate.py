"""CPU verification of native stage, materials, control packets and obstacles."""
from pxr import Usd,UsdPhysics,UsdUtils
import argparse,json
from pathlib import Path
from maps.native import Native
from maps.farm import Farm
from v88.site import Site
import numpy as np
root=Path('data/maps/rc1/SolarLab-Maps.usda')
layers,assets,missing=UsdUtils.ComputeAllDependencies(str(root))
print('dependencies',len(layers),len(assets),missing)
assert not missing and not any('72_cell' in str(x).lower() for x in [*assets,*layers])
st=Usd.Stage.Open(str(root));st.SetEditTarget(st.GetSessionLayer());world=st.GetPrimAtPath('/World')
for key,path in world.GetCustomDataByKey('solarlab:sites').items():
    if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
    world.GetVariantSet('map').SetVariantSelection(key)
    site=Farm(path) if key=='europe' else Site(path)
    colliders=sum(p.HasAPI(UsdPhysics.CollisionAPI) for p in st.Traverse())
    assert colliders>0
    print(key,'colliders',colliders,site.hash)
    args=argparse.Namespace(weather='live',inputs=root.parent/'inputs.json',hour=12,cloud=0,wind=.18,aod=0,rain=0,out=None)
    weather=Native(st,key,site,args);weather.update(5);assert len(weather.cloud.GetPointsAttr().Get())>0
    weather.update(31);assert len(weather.cloud.GetPointsAttr().Get())==0;weather.close()
    print(key,'NATIVE PASS')
