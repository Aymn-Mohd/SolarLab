from .est import *
POLICIES=['none','fixed','threshold','risk','price','planner','weekly','targeted','random','gru','oracle']
class Budget:
    """Each row service is a separate round trip from a central headland depot."""
    def __init__(self,w):
        self.w=w;r=w.base['rover'];s=w.cfg['service'];f=w.base['farm'];self.s=s
        self.distance=2*abs(np.arange(w.n)-(w.n-1)/2)*f['row_pitch_m']+2*(w.route['span_m']+4)
        self.travel=self.distance/r['speed_mps']
        self.drive=self.travel*sum(r['P_'+k+'_w'] for k in ['drive','idle','payload'])/3600
        self.scan_wh=s['inspect_s']*(r['P_idle_w']+r['P_payload_w'])/3600
        self.max_wh=r['battery_wh']*(1-s['reserve'])
        self.wh=self.seconds=0.;self.jobs=[]
    def add(self,i,kind):
        clean=kind=='clean'
        work=self.s['clean_wh'] if clean else self.scan_wh
        wh=self.drive[i]+work
        dt=self.travel[i]+self.s['clean_s' if clean else 'inspect_s']
        meter=wh/self.s['eta'];charge=meter*3600/self.s['charger_w']
        if self.wh+wh>self.max_wh or self.seconds+dt+charge>self.s['max_s']:return False
        self.wh+=wh;self.seconds+=dt+charge
        self.jobs.append(dict(row=int(i),action=kind,travel_m=self.distance[i],drive_wh=self.drive[i],work_wh=work,elapsed_s=dt,charge_s=charge,meter_wh=meter,remaining_wh=self.w.base['rover']['battery_wh']-self.wh))
        return True
def plan(w,k,policy,x,unc,rates,budget):
    s=budget.s;loss=1-x;threshold=s['threshold']
    if policy=='none' or k==w.d-1:return []
    priority=loss.copy()
    if policy=='risk':priority-=unc
    if policy=='fixed':
        priority=np.where((np.arange(w.n)-1)//s['max_rows']%s['interval']==(k+1)%s['interval'],1.,-1.)
    if policy in ['price','planner']:
        # Known tariff calendar. Forecast energy from past days only.
        H=min(s['horizon'],w.d-1-k)
        predicted=w.clean_ac[max(0,k-6):k+1].sum(1).mean()/1000
        value=np.maximum(loss-w.cfg['dust']['residual'],0)*predicted
        cost=(budget.drive+s['clean_wh'])/s['eta']/1000
        if policy=='price':
            priority=value*w.price[k+1]-cost*w.price[k];threshold=0
        else:
            # Receding one-service rollout vs delaying each action. No future weather access.
            days=np.arange(H)
            benefit=(loss[:,None]-w.cfg['dust']['residual']+rates[:,None]*days)*predicted*(H-days)-cost[:,None]
            later=np.maximum(0,benefit[:,1:].max(1)) if H>1 else 0
            priority=(benefit[:,0]-later)/(budget.travel+s['clean_s']);threshold=0
    clean=[]
    for i in np.argsort(-priority):
        if i==0:continue
        if priority[i]<=threshold:break
        if budget.add(i,'clean'):clean.append(int(i))
        if len(clean)==s['max_rows']:break
    return clean
def run(w,policy,detail=False,base=None):
    if policy not in POLICIES:raise ValueError(policy)
    s=w.cfg['service'];d,n=w.d,w.n
    f=Filter(n);bands=json.loads((ROOT/'v3/bands.json').read_text())
    if policy=='gru':net=Ensemble()
    loss=np.zeros(n);prior=np.zeros(n,bool)
    sr=np.zeros((d,n));obs=sr.copy();est=sr.copy();width=sr.copy();inspection=np.full_like(sr,np.nan)
    actions=[];spend=np.zeros(d);hours=np.zeros(d);washed=np.zeros((d,n),bool)
    rng=np.random.default_rng([w.cfg['seed'],982])
    for k in range(d):
        loss=w.advance(loss,k,prior);sr[k]=1-loss
        obs[k]=sr[k]*w.scale[k]
        x,u=f.step(obs[k],prior,w.reset[k],w.cfg['dust']['residual'])
        band=u*bands['kf'];budget=Budget(w)
        if policy=='gru':
            hist=obs[max(0,k-6):k+1]
            feat=features(hist[None])[0];x,u=net.predict(np.pad(feat,((7-len(feat),0),(0,0),(0,0))).transpose(1,0,2))
            band=u*bands['gru'];x[0]=1
        if policy=='oracle':x=sr[k].copy();band[:]=0
        if policy in ['weekly','targeted','random'] and k<d-1:
            if policy=='targeted':
                i=np.argmax(u[1:])+1;request=band[i]>.01
            elif policy=='weekly':i=(k//7)%(n-1)+1;request=k%7==6
            else:i=int(rng.integers(1,n));request=rng.random()<1/7
            if request and budget.add(i,'inspect'):
                inspection[k,i]=sr[k,i]+w.scan[k,i]
                f.update(inspection[k],max(1e-12,s['inspect_sd']**2))
                x=f.x.copy();band=bands['kf']*np.sqrt(f.a)
        est[k]=x;width[k]=band
        ids=plan(w,k,policy,x,band,f.rate,budget)
        prior=washed[k];prior[ids]=True
        for job in budget.jobs:actions.append(dict(day=k,policy=policy,**job))
        spend[k]=budget.wh/s['eta']/1000;hours[k]=budget.seconds/3600
    dc=w.clean[:,:,None]*sr[:,None,:]
    ac,clip,cur=w.export(dc);daily=ac.sum((1,2))/1000
    if base is None:
        if policy=='none':base=daily
        else:base=run(w,'none')['daily']
    gross=daily-base
    result=dict(policy=policy,daily=daily,net_kwh=(gross-spend).sum(),gross_kwh=gross.sum(),meter_kwh=spend.sum(),time_h=hours.sum(),cleans=int(washed.sum()),inspections=int(np.isfinite(inspection).sum()),max_night_h=hours.max(),max_wh=spend.max()*1000*s['eta'])
    if detail:result.update(sr=sr,obs=obs,estimate=est,half_width=width,inspection=inspection,actions=actions,clean=washed,spend=spend,hours=hours,dc=dc,ac=ac,clip=clip,cur=cur,gross=gross)
    return result
