// Synthetic SI surface law. ENU, positive grades rise east/north.
export const groundKeys=['grade','cross','rollHeight','rough','rut','terrainSeed']
export function height(c,x,y){
  const p=c.terrainSeed*0.731
  return .01*(c.grade*x+c.cross*y)+c.rollHeight*Math.sin(.63*x+p)*Math.cos(.47*y-p)
    +c.rough*Math.sin(3.1*x+p)*Math.cos(2.8*y+p)
    -c.rut*Math.exp(-(((Math.abs(y-c.pitch*(Math.floor(y/c.pitch)+.5))-.245)/.12)**2))
}
export function ground(c,l){
  if(!groundKeys.slice(0,-1).some(k=>c[k]))return
  l.terrain=Object.fromEntries([...groundKeys,'pitch'].map(k=>[k,c[k]]))
  for(const p of l.panels){
    p.base=height(c,p.x,p.y)
    p.z+=p.base
    for(const k of [-1,0,1])for(const j of [-1,0,1]){
      const d=k*c.length/2
      if(p.z+d*Math.sin(c.tilt*Math.PI/180)-height(c,p.x+j*c.width/2,p.y+d*Math.cos(c.tilt*Math.PI/180))<.18)
        throw Error('Insufficient terrain clearance')
    }
  }
  l.path=[]
  let last,extra=0
  for(const s of l.segments){
    const n=Math.ceil(s.len/.08)
    for(let i=0;i<=n;i++){
      const x=s.x+s.dx*i/n,y=s.y+s.dy*i/n,z=height(c,x,y)
      if(last){
        const dz=z-last.z,dl=Math.hypot(x-last.x,y-last.y)
        extra+=(35*9.81*(Math.max(0,dz)/.7+.02*(Math.hypot(dl,dz)-dl))+12*dl*(c.rough+c.rut))/3600
      }
      last={x,y,z,d:s.start+s.len*i/n,extra}
      l.path.push(last)
    }
  }
  l.ascentWh=extra
  l.descentWh=extra-35*9.81*(last.z-l.path[0].z)/.7/3600
}
export function contact(c,l,r){
  if(!l.terrain)return r
  const cs=Math.cos(r.yaw),sn=Math.sin(r.yaw)
  const wheels=[]
  for(const x of [-.22,.22])for(const y of [.245,-.245]){
    const X=r.x+x*cs-y*sn,Y=r.y+y*cs+x*sn
    wheels.push([X,Y,height(c,X,Y)])
  }
  const [a,b,d,e]=wheels.map(v=>v[2])
  const z=(a+b+d+e)/4,pitch=Math.atan((d+e-a-b)/.88),roll=Math.atan((a+d-b-e)/.98)
  const count=Math.floor(r.traveled/l.distance),reverse=count%2
  const u=r.traveled-count*l.distance,dist=reverse?l.distance-u:u
  let lo=0,hi=l.path.length-1
  while(hi-lo>1){const m=(lo+hi)>>1;if(l.path[m].d<dist)lo=m;else hi=m}
  const f=l.path[lo],g=l.path[hi],t=(dist-f.d)/(g.d-f.d||1)
  const h=f.extra+t*(g.extra-f.extra),Z=f.z+t*(g.z-f.z)
  const extra=Math.floor(count/2)*(l.ascentWh+l.descentWh)+(reverse?l.ascentWh+l.descentWh-h+35*9.81*(Z-l.path[0].z)/.7/3600:h)
  const need=r.need+Math.ceil(c.passes/2)*l.ascentWh+Math.floor(c.passes/2)*l.descentWh
  if(need>c.battery)throw Error('Terrain mission exceeds battery. Shorten route or increase battery.')
  return {...r,wheels,z,pitch,roll,terrainWh:extra,wh:r.wh+extra,remaining:r.remaining-extra,need}
}
export function advance(a,dt){
  const c=a.c,rain=c.rain*dt/3600
  a.wet=1-(1-a.wet)*Math.exp(-rain*1.5)
  a.wet*=Math.exp(-dt*(1+.08*c.wind+Math.max(0,c.air-20)*.025)/2700)
  const inc=dt*c.rate/8640000*c.soil*(.5+c.wind/4)*(1-c.moisture/100)*(1-a.wet)
  const wash=Math.exp(-rain*(.025+.18*Math.min(1,c.rain/12)))
  for(let i=1;i<a.loss.length;i++){
    const mud=a.loss[i]*(1-Math.exp(-rain*.12*Math.max(0,1-c.rain/5)))
    a.mud[i]=Math.min(.3,(a.mud[i]+mud)*Math.sqrt(wash))
    a.loss[i]=Math.min(.3-a.mud[i],Math.max(0,(a.loss[i]-mud)*wash+inc*a.factors[i]))
  }
}
export function surface(a){
 const c=a.c
 return {wet:a.wet,mud:[...a.mud],loose:[...a.loss],rain:c.rain,bearing:c.bearing,wind:c.wind,
  airborne:Math.min(1,Math.max(0,c.wind-3)*c.soil*(1-c.moisture/100)*(1-a.wet)/18),
  film:1-.025*a.wet,albedo:c.albedo*(1-.32*a.wet),turbidity:c.turbidity}
}
