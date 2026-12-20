"""RQ3 stand-in: how much the frozen RQ2 scheduling conclusions depend on each uncalibrated assumption.

Plan (post-freeze, descriptive; every number is simulated and uncalibrated)
- Cells are exactly solar.study.cell: 'small' (4 rows, 7 dry days, accelerated dust, one service a night,
  exhaustive exact() optimum) and 'default' (40 rows, 120 days, event scenario). The threshold stays at the
  frozen v3/tuning.json value (.01) and is never retuned on these results.
- Seeds 5000-5049: the frozen RQ2 scheduling histories, already reused post-freeze by v3/sensitivity.py.
  Test seeds 0-4 are never touched (World also rejects seeds below 5).
- OAT: each factor in FACTORS is moved alone from the cell nominal. World draws every random stream from
  spawned seeds (see test_independence), so weather, layout and noise stay paired across levels and policies.
- solar/control.py and solar/study.py are hash-frozen (v3/freeze.sha256), so a factor is applied by patching,
  in this process only, solar.study.World (config change after the cell's own variant settings) and
  solar.control.plan (soiling-estimate error added to the estimate the scheduler sees, non-oracle policies, same draws).
- Estimator error levels come from SolarFusion-MM validation MAE: 0.19 pp fused nominal, 0.40 pp fused under
  +2% gain, 1.9 pp power-only under +2% gain. Gaussian sd = MAE*sqrt(pi/2); bias at the same magnitudes.
- Joint pass after OAT: 400-point Latin hypercube on the 40-row cell over the same ranges, standardised rank
  regression of threshold net kWh and threshold regret against the best policy.
Usage: python -m v3.rq3 run | lhs | report
"""
from solar.study import *
import solar.study as S,solar.control as C
from contextlib import contextmanager
from scipy.stats import qmc
SEEDS=range(5000,5050)
CELLS={'small':4,'default':40}
SD=np.sqrt(np.pi/2)
# name: (section, key, OAT levels, multiplicative, source)
FACTORS=dict(
    dust_rate=('dust','rate',[.03,.06,.125,.25,.5,.75,1.5,2,3,4],True,'x cell nominal (0.15 %/day; 0.9 %/day small). Dry-climate soiling literature spans ~0.05-0.6 %/day'),
    event_loss=('dust','event_loss',[0,.04,.14,.2],False,'storm deposit on every 6th row; .14 is the frozen dust stress case'),
    residual=('dust','residual',[0,.01,.02,.035,.05],False,'post-wash loss; .035 is the frozen residual variant'),
    clean_wh=('service','clean_wh',[0,25,40,60.28,75,90,100,105,110,115,120,125,150,200,250],False,'rover Wh per wash; 60.28 benchmark report, 90 frozen tight variant'),
    clean_s=('service','clean_s',[120,420,600,900],False,'seconds per wash; 420 frozen tight variant'),
    speed=('rover','speed_mps',[.2,.3,.6,.8],False,'rover speed; .3 frozen tight variant'),
    battery_wh=('rover','battery_wh',[240,360,720,960],False,'pack size; 240 frozen tight variant'),
    reserve=('service','reserve',[0,.2,.3,.5],False,'unusable battery fraction'),
    charger_w=('service','charger_w',[90,120,360,720],False,'depot charger power'),
    charge_eta=('service','eta',[.75,.8,.95],False,'battery/meter round-trip efficiency'),
    night_s=('service','max_s',[1800,3600,5400],False,'service window per night; 1800 frozen tight variant'),
    export_fraction=('environment','export_fraction',[.7,.8,1.],False,'export cap as fraction of DC rating'),
    inverter_ratio=('environment','inverter_ratio',[.8,1.,1.1],False,'inverter AC/DC ratio (CEC/inverter stand-in)'),
    cloud_sigma=('environment','cloud_sigma',[.05,.3,.6],False,'daily cloud dimming; .6 frozen dim case; ~0 is clear-sky days'),
    rain_days=('weather','rain_days_per_year',[0,3,12,24,48],False,'washing rain events/yr (Dubai ~5-10)'),
    est_sd=('est','sd',[.0019*SD,.0040*SD,.019*SD],False,'SolarFusion-MM MAE .19/.40/1.9 pp as zero-mean noise'),
    est_bias=('est','bias',[-.019,-.004,.004,.019],False,'SolarFusion-MM .40/1.9 pp as bias (+ = estimate too clean, e.g. +2% gain)'),
)
SKIP={('small','rain_days')}  # the exact benchmark is defined on dry days
RANKED=[p for p in POLICIES if p!='oracle']  # oracle is diagnostic only (PROTOCOL.md)
def apply(c,changes):
    for name,v in changes.items():
        sec,key,_,mult,_=FACTORS[name]
        if sec!='est':c[sec][key]=c[sec][key]*v if mult else v
    return c
@contextmanager
def perturb(changes):
    world,plan=S.World,C.plan
    sd,bias=changes.get('est_sd',0.),changes.get('est_bias',0.)
    def noisy(w,k,policy,x,*a):
        if policy=='oracle':return plan(w,k,policy,x,*a)
        x=x+bias+sd*np.random.default_rng([w.cfg['seed'],3982,k]).normal(size=w.n);x[0]=1
        return plan(w,k,policy,x,*a)
    S.World=lambda c:world(apply(c,changes))
    if sd or bias:C.plan=noisy
    try:yield
    finally:S.World,C.plan=world,plan
def job(a):
    seed,variant,factor,level,changes=a
    with perturb(changes):out=cell(seed,CELLS[variant],variant)
    return [dict(r,cell=variant,factor=factor,level=level) for r in out]
def oat_jobs():
    for v in CELLS:
        for s in SEEDS:
            yield s,v,'nominal',np.nan,{}
            for f,(_,_,levels,_,_) in FACTORS.items():
                if (v,f) not in SKIP:
                    for x in levels:yield s,v,f,x,{f:x}
def lhs_jobs(n=400):
    names=list(FACTORS);u=qmc.LatinHypercube(d=len(names),seed=4982026).random(n)
    for i,row in enumerate(u):
        # Uniform over each OAT range, except dust rate: log-uniform .25-4x (the fine low tail is for break-even only).
        ch={f:float(.25*16**q) if f=='dust_rate' else float(min(FACTORS[f][2])+q*(max(FACTORS[f][2])-min(FACTORS[f][2]))) for f,q in zip(names,row)}
        yield SEEDS[i%len(SEEDS)],'default','lhs',i,ch
def execute(jobs,dest):
    with ProcessPoolExecutor(10) as pool:t=pd.DataFrame([r for out in pool.map(job,list(jobs),chunksize=8) for r in out])
    Path(dest).parent.mkdir(parents=True,exist_ok=True);t.to_parquet(dest,index=False);return t
def contrasts(g):
    """Per seed: winner among ranked policies, regret of threshold vs that winner and vs exact."""
    p=g.pivot(index='seed',columns='policy',values='net_kwh')
    best=p[RANKED].max(1)
    return pd.DataFrame(dict(threshold=p.threshold,best=best,regret=best-p.threshold,
        gap_exact=g.groupby('seed').upper_kwh.first()-p.threshold,winner=p[RANKED].idxmax(1),
        **{f'{q}-thr':p[q]-p.threshold for q in ['gru','planner','risk','weekly','fixed','none']}))
def srrc(X,y):
    """Standardised rank regression coefficients and R^2 (linear model on ranks)."""
    r=lambda a:(pd.Series(a).rank().values-1)/(len(a)-1)
    A=np.column_stack([r(X[:,j]) for j in range(X.shape[1])]);b=r(y)
    A=(A-A.mean(0))/A.std(0);b=(b-b.mean())/b.std()
    coef,*_=np.linalg.lstsq(np.column_stack([A,np.ones(len(b))]),b,rcond=None)
    pred=A@coef[:-1]+coef[-1]
    return coef[:-1],1-((b-pred)**2).sum()/((b-b.mean())**2).sum()
# ---------------------------------------------------------------- report (python -m v3.rq3 report)
OUT=ROOT/'docs/reports/rq3'
PRIMARY=['gru','planner','risk','weekly']  # frozen RQ2 primary contrasts versus threshold
def verdict(d,rng):
    """Paired seed bootstrap as in PROTOCOL.md: 95% interval of mean(policy - threshold)."""
    lo,hi=np.quantile(rng.choice(d,(10000,len(d)),replace=True).mean(1),[.025,.975])
    return 'policy better' if lo>0 else 'threshold better' if hi<0 else 'inconclusive'
def cliff(variant):
    """Largest Wh per wash that still fits the night window and battery, nearest and farthest row (nominal world)."""
    c=scenario(SEEDS[0],'event',CELLS[variant])
    if variant=='small':c['days']=7;c['service']['max_rows']=1
    b=Budget(World(c));s=b.s
    e=np.minimum((s['max_s']-b.travel-s['clean_s'])*s['charger_w']*s['eta']/3600,b.max_wh)-b.drive
    return float(e[1:].max()),float(e[1:].min()),b
def summary(t):
    rng=np.random.default_rng(4982026);rows=[]
    for (c,f,l),g in t.groupby(['cell','factor','level'],dropna=False):
        k=contrasts(g);m=g.groupby('policy').net_kwh.mean()[RANKED].sort_values(ascending=False)
        rec=dict(cell=c,factor=f,level=l,thr_mean=k.threshold.mean(),thr_min=k.threshold.min(),thr_max=k.threshold.max(),
                 winner=m.index[0],winner_margin=m.iloc[0]-m.iloc[1],thr_rank=list(m.index).index('threshold')+1,
                 regret_best=k.regret.mean(),thr_best_share=(k.regret<=1e-9).mean())
        if c=='small':
            up=g.groupby('seed').upper_kwh.first();ok=up>=.1
            rec.update(exact_mean=up.mean(),gap_exact=k.gap_exact.mean(),gap_exact_max=k.gap_exact.max(),
                       capture=(k.threshold/up)[ok].mean() if ok.any() else np.nan)
        for q in PRIMARY:rec[q+'-thr']=k[q+'-thr'].mean();rec[q+'_verdict']=verdict(k[q+'-thr'].values,rng)
        rows.append(rec)
    return pd.DataFrame(rows)
def report():
    import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#999','axes.grid':True,'grid.color':'#e6e6e6','grid.linewidth':.6,'axes.axisbelow':True})
    BLUE,ORANGE,AQUA,YELLOW,INK='#257de0','#f47230','#00b894','#f2a600','#666666'
    OUT.mkdir(parents=True,exist_ok=True)
    t=pd.read_parquet('data/v3/rq3/oat.parquet');L=pd.read_parquet('data/v3/rq3/lhs.parquet')
    nom=t[t.factor=='nominal']
    n=nom.groupby(['cell','policy']).net_kwh.agg(['mean','min','max'])
    up=nom.groupby(['cell','seed']).upper_kwh.first()
    n['capture_vs_exact']=[(nom[(nom.cell==c)&(nom.policy==p)].set_index('seed').net_kwh/up[c]).mean() if c=='small' else np.nan for c,p in n.index]
    n.round(3).to_csv(OUT/'nominal.csv')
    s=summary(t);s.round(4).to_csv(OUT/'oat_summary.csv',index=False)
    # tornado: swing of each factor's level means around the cell nominal
    fig,axes=plt.subplots(1,2,figsize=(10,5.2))
    tor={}
    for ax,(cell,col,label) in zip(axes,[('default','thr_mean','(a) 40 rows, 120 days: threshold net kWh\n     − nominal'),('small','gap_exact','(b) 4-row exact benchmark: threshold regret\n     to exact() optimum − nominal (kWh)')]):
        a=s[s.cell==cell];base=a[a.factor=='nominal'][col].iloc[0];a=a[a.factor!='nominal']
        g=a.groupby('factor')[col].agg(['min','max'])-base;g['swing']=g['max']-g['min'];g=g.sort_values('swing');tor[cell]=g
        y=np.arange(len(g))
        ax.barh(y,g['min'].clip(upper=0),color=ORANGE,height=.6,label='decrease')
        ax.barh(y,g['max'].clip(lower=0),color=BLUE,height=.6,label='increase')
        ax.set_yticks(y,g.index);ax.axvline(0,color='#333',lw=.8);ax.set_title(label,fontsize=9,loc='left')
        for yi,(lo,hi) in enumerate(zip(g['min'],g['max'])):ax.text(hi if hi>0 else 0,yi,f' {hi-lo:,.0f}' if hi-lo>=10 else f' {hi-lo:.2g}',va='center',fontsize=7,color=INK)
        ax.grid(axis='y',visible=False);ax.legend(frameon=False,loc='lower right',fontsize=8)
    fig.suptitle('RQ3 one-at-a-time sensitivity (simulated, uncalibrated; mean of seeds 5000–5049; label = swing)',fontsize=10)
    fig.tight_layout();fig.savefig(OUT/'tornado.png',dpi=160);plt.close(fig)
    pd.concat(tor,names=['cell']).round(4).to_csv(OUT/'tornado.csv')
    # break-even 1: net kWh vs wash energy, with the analytic feasibility cliff
    fig,axes=plt.subplots(1,2,figsize=(10,3.8));cl={}
    for ax,cell in zip(axes,['default','small']):
        a=t[(t.cell==cell)&(t.factor.isin(['clean_wh','nominal']))].copy()
        a.loc[a.factor=='nominal','level']=50.
        g=a.groupby(['level','policy']).net_kwh.agg(['mean','min','max']).reset_index()
        for p,col in [('threshold',BLUE),('planner',ORANGE),('gru',AQUA)]:
            q=g[g.policy==p];ax.plot(q.level,q['mean'],color=col,lw=2,marker='o',ms=3,label=p)
            if p=='threshold':ax.fill_between(q.level,q['min'],q['max'],color=col,alpha=.12,lw=0,label='threshold min–max')
        if cell=='small':
            e=a.groupby('level').upper_kwh.mean();ax.plot(e.index,e.values,color=YELLOW,lw=2,ls='--',label='exact() optimum')
        hi,lo,_=cliff(cell);cl[cell]=(hi,lo)
        ax.axvspan(lo,hi,color='#999',alpha=.18,lw=0);ax.axvline(60.28,color='#333',lw=.8,ls=':')
        ax.text(60.28,ax.get_ylim()[1]*.97,' 60.28 Wh\n (report)',fontsize=7,va='top',color=INK)
        ax.text(hi+3,ax.get_ylim()[1]*.55,'← washes stop\n   fitting the night',fontsize=7,ha='left',color=INK)
        ax.set_xlabel('rover energy per wash (Wh)');ax.set_ylabel('net recovered kWh vs no cleaning')
        ax.set_title(f"{'40 rows, 120 days' if cell=='default' else '4-row exact benchmark, 7 days'}",fontsize=9,loc='left')
        ax.legend(frameon=False,fontsize=8)
    fig.suptitle('Break-even 1: net energy vs wash energy (simulated; shaded = threshold min–max over 50 seeds; grey = analytic cliff, farthest→nearest row)',fontsize=9)
    fig.tight_layout();fig.savefig(OUT/'breakeven_wash.png',dpi=160);plt.close(fig)
    # break-even 2 (analytic): soiling loss at which one wash pays back its meter energy within H days
    _,_,b=cliff('default');w=b.w;row=w.clean_ac.sum(1).mean()/1000;res=w.cfg['dust']['residual']
    E=np.linspace(0,cl['default'][0],100);fig,ax=plt.subplots(figsize=(6,3.6));be={}
    for H,col in [(1,BLUE),(7,ORANGE),(30,AQUA)]:
        Ls=100*(res+(b.drive.mean()+E)/b.s['eta']/1000/(row*H));ax.plot(E,Ls,color=col,lw=2,label=f'payback within {H} d')
        be[H]=float(100*(res+(b.drive.mean()+50)/b.s['eta']/1000/(row*H)))
    ax.axhline(100*json.loads((ROOT/'v3/tuning.json').read_text())['threshold'],color='#333',lw=.8,ls='--')
    ax.text(2,.99,'frozen threshold 1%',fontsize=7,color=INK,va='top')
    ax.set_xlabel('rover energy per wash (Wh)');ax.set_ylabel('break-even row soiling loss (%)');ax.legend(frameon=False,fontsize=8)
    ax.set_title(f'Break-even 2 (analytic, 40-row nominal): clean row ≈ {row:.1f} kWh/day, residual {100*res:.1f} pp',fontsize=8,loc='left')
    fig.tight_layout();fig.savefig(OUT/'breakeven_loss.png',dpi=160);plt.close(fig)
    # joint Latin-hypercube pass
    J=pd.DataFrame([dict(i=i,**contrasts(g).iloc[0][['threshold','regret','winner']+[q+'-thr' for q in PRIMARY]]) for i,g in L.groupby('level')]).set_index('i')
    ch=pd.DataFrame([c for *_,c in lhs_jobs()])  # the same deterministic design, row i = job i
    X=ch.loc[J.index,list(FACTORS)].values;sr=[]
    for y in ['threshold','regret']+[q+'-thr' for q in PRIMARY]:
        coef,r2=srrc(X,J[y].astype(float).values);sr.append(dict(response=y,R2=r2,**dict(zip(FACTORS,coef))))
    sr=pd.DataFrame(sr);sr.round(3).to_csv(OUT/'lhs_srrc.csv',index=False)
    lhs=dict(n=len(J),winner_counts=J.winner.value_counts().to_dict(),threshold_negative_share=float((J.threshold<0).mean()),
             threshold_zero_share=float((J.threshold.abs()<1e-9).mean()),**{q+'_beats_thr_share':float((J[q+'-thr']>1e-9).mean()) for q in PRIMARY},
             regret_mean=float(J.regret.mean()),regret_p95=float(J.regret.quantile(.95)))
    extra=dict(cliff_wh=cl,breakeven_loss_pct_at_50wh=be,row_kwh_day=row,
               energy_breakeven_wh=float(1000*b.s['eta']*nom[(nom.cell=='default')&(nom.policy=='threshold')].pipe(lambda d:(d.gross_kwh/d.cleans).mean())-b.drive.mean()),lhs=lhs)
    write(OUT/'headline.json',extra);print(json.dumps(extra,indent=1,default=str))
if __name__=='__main__':
    if sys.argv[1]=='run':execute(oat_jobs(),'data/v3/rq3/oat.parquet')
    elif sys.argv[1]=='lhs':execute(lhs_jobs(),'data/v3/rq3/lhs.parquet')
    else:report()
