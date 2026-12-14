"""Independent layout variation. No fiducials, text or projected labels."""
import numpy as np
from pxr import UsdGeom as U
def add(stage,seed):
 rng=np.random.default_rng([seed,812])
 boxes=[]
 def block(pos,size,rgb):
  i=len(boxes);boxes.append((pos,size,rgb))
  o=U.Cube.Define(stage,f'/World/Service/b{i}');o.CreateSizeAttr(1)
  o.AddTranslateOp().Set(tuple(map(float,pos)));o.AddScaleOp().Set(tuple(map(float,size)))
  o.CreateDisplayColorAttr([tuple(map(float,rgb))])
 steel=(.22,.25,.26);white=(.78,.78,.72);dark=(.04,.05,.045)
 # Equipment and fencing are outside the swept body envelope at x<=17.4 or y<=9.4.
 for y in np.arange(-2,17,1.6):
  block([20,y,.87],[.08,.08,1.74],steel)
 for z in [.17,.65,1.27,1.61]:block([20,7,z],[.05,20,.045],steel)
 for x in range(15,20):
  block([x,12.95,.85],[.07,.07,1.7],steel)
 for z in [.21,.55,1.2]:block([17,12.95,z],[4,.06,.05],steel)
 for y in [.1,2.6,6.2,9.9,12.3]:
  h=rng.uniform(1.45,2.3)
  block([19,y,.12],[1.1,1.7,.24],(.4,.4,.38))
  block([19,y,h/2+.24],[.81,1.38,h],white)
  block([19,y,h+.27],[.91,1.5,.06],steel)
  for j in range(rng.integers(4,10)):
   block([18.58,y-.32,.47+.06*j],[.04,.4,.03],dark)
  block([18.58,y+.24,h*.68],[.045,.33,.24],steel)
  block([18.55,y+.24,h*.68],[.02,.24,.13],dark)
  block([18.57,y,.24+h/2],[.05,.013,h],steel)
  for j in range(3):block([18.56,y+.2+.11*j,.56],[.07,.055,.32],(.16,.18,.15))
 for x in [14.45,16.8]:
  block([x,11.1,.66],[.68,.48,1.32],white)
  for j in range(8):block([x,10.84,.62+.055*j],[.45,.04,.027],dark)
 # Small gravel clumps on both shoulders, not on the swept path.
 for i in range(260):
  x,y=rng.uniform(12,19.8),rng.uniform(.4,11)
  if x<14.95 or abs(np.hypot(x-14,y-6)-3)<.78:continue
  r=rng.uniform(.055,.21)
  block([x,y,.22*r],[r,1.2*r,.44*r],np.array([.41,.32,.21])*rng.uniform(.3,1.45))
 return len(boxes)
