"""Positive and negative controls on exported temperatures. No synthetic defect in raw frames."""
import sys,json
from pathlib import Path
import numpy as np,cv2

def detect(image):
    # 3 K over the warmest neighbouring pixel in a square ring.
    # The central 5x5 is excluded. Intended for compact anomalies only.
    ring=np.ones((9,9),'u1');ring[2:7,2:7]=0
    delta=image.astype(float)-cv2.dilate(image,ring)
    n,l,stats,_=cv2.connectedComponentsWithStats((delta>=300).astype('u1'))
    return [r for r in stats[1:].tolist() if r[-1]>=3]

def run(d,out):
    info=json.loads((d/'summary.json').read_text())
    inv={v:k for k,v in info['ids'].items()}
    best=0;negative=0;frames=0
    for file in sorted(d.glob('*.npz')):
        with np.load(file) as data:
            for k in ['inspection','side','nav']:
                image=data[k+'_thermal'];ids=data[k+'_instance']
                panel=(data[k+'_semantic']==info['classes']['panel'])
                frames+=1;negative+=len(detect(image))
                for n in np.unique(ids[panel]):
                    dist=cv2.distanceTransform((ids==n).astype('u1'),cv2.DIST_L2,3)
                    dist[:5]=dist[-5:]=0;dist[:,:5]=dist[:,-5:]=0
                    if dist.max()>best:
                        best=dist.max();y,x=np.unravel_index(dist.argmax(),dist.shape)
                        example=file.stem,k,inv[n],image.copy(),int(x),int(y)
    frame,k,p,raw,x,y=example;hot=raw.copy();hot[y-1:y+2,x-1:x+2]+=800
    found=detect(hot);assert any(a<=x<a+w and b<=y<b+h for a,b,w,h,_ in found)
    np.save(out/(d.name+'-positive.npy'),hot)
    def show(z):
        return cv2.applyColorMap(np.clip((z.astype(float)-29815)*255/40,0,255).astype('u1'),cv2.COLORMAP_INFERNO)
    pair=cv2.resize(np.hstack([show(raw),show(hot)]),None,fx=4,fy=4,interpolation=cv2.INTER_NEAREST)
    cv2.rectangle(pair,((160+x-3)*4,(y-3)*4),((160+x+4)*4,(y+4)*4),(0,255,0),2)
    cv2.imwrite(str(out/(d.name+'.png')),pair)
    return dict(map=d.name,frame=frame,camera=k,panel_id=p,positive_pixel=[x,y],positive_delta_c=8,detected=found,negative_images=frames,false_regions=negative)
if __name__=='__main__':
    out=Path(sys.argv[2]);out.mkdir()
    results=[run(Path(sys.argv[1])/k,out) for k in ['sand','europe','agri']]
    (out/'results.json').write_text(json.dumps(results,indent=2));print(results)
