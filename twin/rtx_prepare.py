"""Dev-only E1a controls. Geometry, dust field, poses and exposure held fixed within seed."""
import json,sys,shutil
from pathlib import Path
from tools.dubai_scene import panel_texture, SKY
profile=sys.argv[1]
assert profile in ['compact','native']
root=Path(sys.argv[2]).resolve()
assert shutil.disk_usage(root.parent).free>12*1024**3
cases=[(sr,55,False) for sr in (1,.95,.90,.80,.65)]+[(1,e,a) for e in (15,35,55,75) for a in (False,True) if (e,a)!=(55,False)]
for seed in [100,101]:
    path=Path('data/v1')/str(seed)/'dry'
    cfg=json.loads((Path('data/dubai/none-45-12')/'snapshot.json').read_text())
    cfg.update(json.loads((path/'mission.json').read_text()))
    info=json.loads((path/'done.json').read_text())
    cfg.update(seed=seed,layout=info['layout'],texture=info['texture'],panels=json.loads((path/'source/layout.json').read_text()),sky_file=str(SKY))
    cfg.pop('totals',None)
    if profile=='compact':cfg['camera'].update(width=320,height_px=240)
    cfg['poses']=cfg['poses'][20:60]
    for i,(sr,elev,aligned) in enumerate(cases):
        folder=root/f'{seed}-{i:02}'
        if (folder/'render.json').exists():continue
        folder.mkdir(parents=True,exist_ok=True)
        cfg['case']=dict(sr=sr,elevation=elev,aligned=aligned,profile=profile)
        cfg['states']=[dict(row=r,sr_true=sr,elevation=elev,azimuth=180 if aligned else 270,dni=800,dhi=140) for r in range(6)]
        for key in cfg['panels']:
            tex=root/f'{seed}-{sr}-{key}.png'
            if not tex.exists():panel_texture(info['texture'],key,sr)[0].save(tex)
            cfg['materials'][key]=str(tex)
        (folder/'snapshot.json').write_text(json.dumps(cfg))
        print(folder)
