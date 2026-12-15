from pathlib import Path
import cv2,json,sys,numpy as np,imageio_ffmpeg as ff
root=Path('data/v8dust')
kit=root/(sys.argv[1] if len(sys.argv)>1 else 'kit3')
movie=json.loads((root/json.loads((kit/'capture.json').read_text())['profile']/'movie.json').read_text())
def get(key):
 a=cv2.imread(str(kit/(key+'.png')))
 assert a.shape==(640,960,3)
 return a
def diff(a,b,y=slice(240,475),x=slice(380,570)):
 return float(cv2.absdiff(get(a),get(b))[y,x].mean())
checks={k:diff('clean',k) for k in ['repeat','airborne','settled','washed']}
checks['ground']=diff('sand','rocks',slice(365,640),slice(20,940))
print(checks,flush=True)
assert checks['settled']>max(checks['washed'],checks['repeat'])*5 and checks['ground']>1
dest=kit/'replay.mp4' if '--isolated' in sys.argv else Path('releases/v0.8-dust-dev/SolarLab-Isaac-Dust.mp4')
stream=ff.write_frames(str(dest),(960,720),fps=10,quality=8,codec='libx264',pix_fmt_in='bgr24',output_params=['-movflags','+faststart'])
stream.send(None)
def put(a,f,title,n):
 canvas=np.zeros((720,960,3),np.uint8);canvas[:640]=a;canvas[640:]=(37,28,16)
 cv2.putText(canvas,'SolarLab   /   Isaac RTX     +     '+title,(24,671),0,.7,(222,239,246),1,cv2.LINE_AA)
 label=f"{f['tick']/30:5.1f} s      All glass   {f['retained']*1000:5.2f} g      Panel r001_p001   {f['dc']:5.1f} W DC"
 cv2.putText(canvas,label,(24,703),0,.68,(192,228,114),1,cv2.LINE_AA)
 for _ in range(n):stream.send(canvas)
 return n
count=0
for i,f in enumerate(movie['frames']):
 key=f['name']
 a=get(key) if key else cv2.imread(str(kit/'motion'/f'{i:04d}.jpg'))
 title={'clean':'Clean reference','washed':'Full wash','settled':'Fully settled'}.get(key,'Pulse and drift' if f['tick']<=180 else 'Settling' if f['tick']<=600 else 'Settling   /   10x')
 count+=put(a,f,title,23 if key in ('clean','washed','settled') else 1)
for k,t in [('sand','Flat control'),('rocks','Rocky strip   /   k = 0.13')]:
 count+=put(get(k),movie['frames'][-2],t,24)
stream.close()
cap=cv2.VideoCapture(str(dest));n=0
while cap.read()[0]:n+=1
assert n==count
checks.update(decoded=n,seconds=n/10,units='Mean absolute 8-bit channel difference from clean glass ROI or sand ground ROI')
((kit if '--isolated' in sys.argv else root)/'checks.json').write_text(json.dumps(checks,indent=2))
print(n)
