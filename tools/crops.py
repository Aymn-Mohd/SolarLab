from power import *
from PIL import Image,ImageDraw
import re
def extract(folder):
    a=json.loads((folder/'snapshot.json').read_text());poses=[];labels=[];crops=[];sheet=[]
    folder=Path(folder);seq='/'.join(folder.parts[-3:])
    (folder/'crops').mkdir(exist_ok=True)
    for meta in sorted(folder.glob('[0-9]*.json')):
        i=int(meta.stem);info=json.loads(meta.read_text());x,y,yaw,corr,sec=info['pose']
        theta=math.radians(a['camera']['pitch']-90)/2
        poses.append(f"{sec} {x} {y} {a['camera']['height']} {math.sin(theta)} 0 0 {math.cos(theta)}")
        image=Image.open(meta.with_suffix('.png'));rgb=np.array(image)
        ids=np.load(meta.with_suffix('.mask.npy'));depth=np.load(meta.with_suffix('.depth.npy')).squeeze()
        assert ids.shape==depth.shape==rgb.shape[:2]
        overlay=rgb.copy();seen=set()
        wh=a['e_total_wh']*sec/a['time_s']
        label=dict(sequence=seq,frame=i,time=a['time'],seconds=sec,x=x,y=y,heading=yaw,corridor=corr,wh=wh,remaining=a['robot']['battery_wh']-wh,panels=[])
        for idx in np.unique(ids):
            path=str(info['ids'].get(str(idx),''))
            match=re.search(r'(r(\d+)_p\d+)/glass',path)
            if not match:continue
            key=match[1];row=int(match[2]);state=a['states'][row]
            assert key in a['panels'] and key not in seen
            seen.add(key);mask=ids==idx
            assert np.isfinite(depth[mask]).all() and depth[mask].min()>0
            ys,xs=np.where(mask);left,top,right,bottom=map(int,(xs.min(),ys.min(),xs.max()+1,ys.max()+1))
            overlay[mask]=.52*rgb[mask]+.48*np.random.default_rng(int(idx)).integers(50,256,3)
            u,v,z,angle,tilt=a['panels'][key];t,b=np.radians([tilt,angle])
            normal=np.array([np.sin(t)*np.sin(b),-np.sin(t)*np.cos(b),np.cos(t)])
            ray=np.array([x-u,y-v,a['camera']['height']-z])
            incidence=float(np.degrees(np.arccos(normal@ray/np.linalg.norm(ray))))
            valid=left>1 and top>1 and right<image.width-1 and bottom<image.height-1 and len(xs)>=1500 and incidence<80 and row>0 and corr==row-1
            rec=dict(panel=key,row=row,instance=int(idx),area=len(xs),bbox=[left,top,right,bottom],angle=incidence,visibility=len(xs)/((right-left)*(bottom-top)),usable=valid,sr=state['sr_true'])
            label['panels'].append(rec)
            if valid:
                crop=Image.fromarray(np.where(mask[:,:,None],rgb,0)).crop(rec['bbox']).resize((224,224))
                name=folder/'crops'/f'{i:04}-{key}.png';crop.save(name)
                crops.append({**state,**rec,'file':str(name),'sequence':seq,'frame':i,'seconds':sec,'wh':wh,'timestamp':a['time']})
        labels.append(label)
        if seen and len(sheet)<12:sheet.append(Image.fromarray(overlay).resize((320,240)))
    if sheet:
        out=Image.new('RGB',(960,240*math.ceil(len(sheet)/3)))
        for j,img in enumerate(sheet):out.paste(img,(j%3*320,j//3*240))
        out.save(folder/'sheet.png')
    (folder/'poses.tum').write_text('\n'.join(poses))
    (folder/'labels.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in labels))
    pd.DataFrame(crops).to_parquet(folder/'crops.parquet',index=False)
    print(folder,len(labels),len(crops),flush=True)
if __name__=='__main__':
    for s in sys.argv[1:]:extract(Path(s))
