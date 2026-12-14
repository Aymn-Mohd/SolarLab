import imageio_ffmpeg as ff,cv2,numpy as np
from pathlib import Path
d=Path('data/v86/rolling-textured/motion')
r=Path('releases/v0.8.6-dev/URDF-rolling.mp4')
s=ff.write_frames(str(r),(960,540),fps=20,codec='libx264',pix_fmt_in='bgr24',quality=8,macro_block_size=2,output_params=['-movflags','+faststart'])
s.send(None)
last=None
for i in range(240):
 a=cv2.imread(str(d/f'{i:04d}.jpg'));assert a.shape==(540,960,3) and not np.array_equal(a,last)
 s.send(a);last=a
s.close()
c=cv2.VideoCapture(str(r));n=0
while c.read()[0]:n+=1
assert n==240;print('DECODED',n)
