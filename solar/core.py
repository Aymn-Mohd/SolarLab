"""Synthetic energy model. One step is one Dubai day. Each hour has weight 1 h."""
from pathlib import Path
import json,hashlib,copy,math,platform,sys
import numpy as np,pandas as pd,pvlib as pv,yaml
import sim
ROOT=Path(__file__).resolve().parents[1]
BASE=yaml.safe_load((ROOT/'v3/farm.yaml').read_text())
def write(path,value):
    path=Path(path);tmp=path.with_name(path.name+'.part')
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False,default=lambda v:v.item() if hasattr(v,'item') else str(v)))
    tmp.replace(path)
def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def farm(config):
    c=copy.deepcopy(sim.DEFAULT)
    for k in ['farm','rover','pv','weather']:c[k].update(config[k])
    c['sim']['days']=config['days']
    sim.validate(c)
    return c
def validate(c):
    if set(c)!=set(BASE) or type(c['seed'])!=int or c['seed']<5:raise ValueError('schema or sealed seed')
    for key in ['environment','service','dust','camera']:
        if set(c[key])!=set(BASE[key]):raise ValueError(key)
    env,s,u=c['environment'],c['service'],c['dust']
    if not all(np.isfinite(x) for group in (env,s,u,c['camera']) for x in group.values() if isinstance(x,(int,float))):raise ValueError('nonfinite')
    if any(x<0 for x in [s['inspect_sd'],s['inspect_s'],s['clean_wh'],env['meter_sd'],env['cloud_sigma'],env['drift'],u['rate'],u['spread']]):raise ValueError('negative parameter')
    if not all(0<=x<=1 for x in [env['missing'],env['ground_albedo'],env['export_fraction'],u['event_loss'],s['threshold']]) or not 0<=u['residual']<=.3 or not 0<=s['reserve']<1 or not 0<s['eta']<=1:raise ValueError('invalid fraction')
    if min(s['max_s'],s['clean_s'],s['charger_w'],env['inverter_ratio'],s['interval'],s['horizon'],s['max_rows'])<=0:raise ValueError('nonpositive capacity')
    if any(type(s[x])!=int for x in ['interval','max_rows','horizon']) or type(u['grace'])!=int or u['grace']<0:raise ValueError('integer counts')
    if not 0<c['camera']['hfov']<180 or len(env['terrain'])!=3 or min(env['terrain'])<0 or max(env['terrain'])>1:raise ValueError('camera or ground')
    return farm(c)
def power(dc,cap,eta,limit):
    ac=pv.inverter.pvwatts(dc,cap,eta)
    return np.minimum(ac,limit),ac>=cap*eta-1e-8,ac>limit
class World:
    def __init__(self,c):
        self.cfg=copy.deepcopy(c);self.base=b=validate(c)
        f,r,w=b['farm'],b['rover'],b['weather'];p=b['pv'];e=c['environment'];u=c['dust']
        n=self.n=f['rows'];d=self.d=c['days']
        rng=[np.random.default_rng(x) for x in np.random.SeedSequence(c['seed']).spawn(14)]
        self.panels,self.layout,self.route=sim.layout(b,rng[0])
        if not self.route['fit']:raise ValueError('infeasible geometry')
        self.texture=int(rng[4].integers(2**31))
        site=b['site'];time=self.time=pd.date_range(b['sim']['start'],periods=24*d,freq='h',tz=site['tz'])
        loc=pv.location.Location(site['lat'],site['lon'],site['tz'],site['altitude_m'])
        pos=loc.get_solarposition(time);sky=loc.get_clearsky(time,solar_position=pos)
        self.elev=pos.apparent_elevation.values.reshape(d,24);self.az=pos.azimuth.values.reshape(d,24)
        k=np.clip(1-e['cloud_sigma']*abs(rng[6].normal(size=(d,1))+.3*rng[7].normal(size=(d,24))),.12,1)
        self.dni=sky.dni.values.reshape(d,24)*k;self.dhi=sky.dhi.values.reshape(d,24)*(1+.3*(1-k))
        ghi=self.dni*np.maximum(0,np.sin(np.radians(self.elev)))+self.dhi
        self.g=pv.irradiance.get_total_irradiance(f['tilt_deg'],180,90-self.elev,self.az,self.dni,ghi,self.dhi,albedo=e['ground_albedo'])['poa_global']
        self.air=w['air_c']+4*np.sin((time.hour.values.reshape(d,24)-9)*np.pi/12)+rng[8].normal(size=(d,1))
        self.temp=pv.temperature.sapm_cell(self.g,self.air,w['wind_mps'],**pv.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_glass'])
        rating=f['panels_per_row']*p['pdc0_w_per_module']
        self.clean=sim.dc(self.g,self.temp,1,rating,p['gamma_pdc'])
        self.cap=rating*e['inverter_ratio'];self.limit=rating*e['export_fraction'];self.eta=p['eta_inv_nom']
        self.clean_ac,clip,cur=self.export(self.clean)
        self.good=(self.g>=400)&(self.elev>max(10,math.degrees(math.atan2(f['length_m']*math.sin(math.radians(f['tilt_deg'])),self.route['gap_m']))))&~clip&~cur
        self.rain=(rng[2].random(d)<w['rain_days_per_year']/365)*rng[2].uniform(8,20,d)
        wet=self.rain>6;self.reset=wet|np.isin(np.arange(d),u['manual_days'])
        self.damp=pd.Series(wet).rolling(max(1,u['grace']),min_periods=1).max().values.astype(bool)
        self.rate=u['rate']*np.exp(u['spread']*rng[1].normal(size=n))
        self.inc=(~self.damp[:,None])*self.rate;self.inc[0]=0
        if 0<=u['event_day']<d:self.inc[u['event_day'],np.arange(n)%6==1]+=u['event_loss']
        self.inc[self.reset]=0;self.inc[:,0]=0
        self.gain=1+e['fixed_gain']+np.linspace(0,e['drift'],d)[:,None]*rng[9].normal(size=n)
        self.gain[:,0]=1
        self.common=np.cumsum(rng[10].normal(0,.0006,d))
        self.factor=(self.gain[:,None,:]+self.common[:,None,None])+e['meter_sd']*rng[3].normal(size=(d,24,n))
        self.missing=rng[11].random((d,n))<e['missing']
        self.scan=rng[12].normal(size=(d,n))*c['service']['inspect_sd']
        self.price=.6+.25*np.sin(np.arange(d)*2*np.pi/7)+.12*np.cos(np.arange(d)*2*np.pi/31)
        self.scale=np.divide((self.factor*self.good[:,:,None]).sum(1),self.good.sum(1)[:,None],out=np.full((d,n),np.nan),where=self.good.sum(1)[:,None]>0)
        self.scale[self.missing]=np.nan
    def export(self,dc):return power(dc,self.cap,self.eta,self.limit)
    def advance(self,loss,k,prior):
        loss=loss.copy();loss[prior]=self.cfg['dust']['residual']
        if self.reset[k]:loss[:]=0
        loss=np.minimum(.3,loss+self.inc[k]);loss[0]=0
        return loss
    def trajectory(self):
        r=self.base['rover'];m=self.route;out=[];dist=0
        for j,(a,b) in enumerate(zip(m['route'],m['route'][1:])):
            delta=np.subtract(b,a);length=np.linalg.norm(delta)
            for l in np.arange(0,length,r['frame_spacing_m']):
                x,y=a+l*delta/length
                out.append([x,y,math.degrees(math.atan2(*delta[::-1])),j//2 if j%2==0 and 0<=x<=m['span_m'] else -1,(dist+l)/r['speed_mps']])
            dist+=length
        out.append([*b,out[-1][2],-1,m['time_s']])
        return out
