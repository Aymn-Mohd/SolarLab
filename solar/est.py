"""Reference-anchored Kalman filter and portable NumPy inference for PyTorch GRUs."""
from .core import *
class Filter:
    def __init__(self,n):
        self.x=np.ones(n);self.rate=np.full(n,.0015)
        self.a=np.full(n,.0001);self.b=np.zeros(n);self.d=np.full(n,1e-6)
        self.bias=0.;self.var=.0001
    def step(self,z,washed,reset,residual):
        self.x-=self.rate
        self.a+=self.d-2*self.b+4e-6;self.b-=self.d;self.d+=1e-8
        if reset:self.x[:]=1;self.a[:]=1e-6;self.b[:]=0
        else:
            self.x[washed]=1-residual-self.rate[washed];self.a[washed]=5e-6;self.b[washed]=0
        self.var+=.0006**2
        if np.isfinite(z[0]):
            k=self.var/(self.var+.004**2);self.bias+=k*(z[0]-1-self.bias);self.var*=1-k
        innov=z-self.bias-self.x
        # Unexpected deposition or common wash can cause a jump. Inflate prior uncertainty.
        self.a+=np.where(abs(innov)>.025,.0025,0)
        self.b[abs(innov)>.025]=0
        self.update(z-self.bias,.004**2+self.var)
        self.x[0]=1
        return self.x.copy(),np.sqrt(self.a)
    def update(self,obs,var):
        finite=np.isfinite(obs);delta=np.where(finite,obs-self.x,0.)
        g=np.where(finite,1/(self.a+var),0)
        u,v=self.a*g,self.b*g
        self.x=np.clip(self.x+u*delta,.65,1.05)
        self.rate=np.clip(self.rate+v*delta,0,.008)
        self.d-=v*self.b;self.a*=1-u;self.b*=1-u
def features(obs):
    z=obs/obs[:,:,0:1]
    z[:,:,0]=1
    return np.stack([np.nan_to_num((z-1)*10,nan=0),np.isfinite(z)],-1).astype('f')
def windows(z):
    return np.lib.stride_tricks.sliding_window_view(np.pad(z,((6,0),(0,0),(0,0))),7,axis=0).transpose(0,1,3,2)
class Ensemble:
    def __init__(self,path=ROOT/'v3/ensemble.npz'):
        with np.load(path) as data:self.w={k:data[k] for k in data}
    def predict(self,x):
        w=self.w
        h=np.zeros((5,len(x),w['out.weight'].shape[-1]),dtype='f')
        sigmoid=lambda a:1/(1+np.exp(-np.clip(a,-50,50)))
        for step in x.transpose(1,0,2):
            i=step@w['rnn.weight_ih_l0'].transpose(0,2,1)+w['rnn.bias_ih_l0'][:,None]
            j=h@w['rnn.weight_hh_l0'].transpose(0,2,1)+w['rnn.bias_hh_l0'][:,None]
            ir,iz,inn=np.split(i,3,2);hr,hz,hn=np.split(j,3,2)
            r=sigmoid(ir+hr);z=sigmoid(iz+hz)
            h=z*h+(1-z)*np.tanh(inn+r*hn)
        y=1+((h@w['out.weight'].transpose(0,2,1))[:,:,0]+w['out.bias'])/10
        return y.mean(0),np.sqrt(y.var(0)+.003**2)
def scenario(seed,case='ordinary',rows=6):
    c=copy.deepcopy(BASE);c['seed']=seed;c['farm']['rows']=rows
    e=c['environment'];u=c['dust']
    if case=='ordinary':u['event_loss']=0
    elif case=='dust':u.update(event_loss=.14,spread=.6)
    elif case=='missing':e['missing']=.3
    elif case=='drift':e['drift']=.035
    elif case=='gain':e.update(fixed_gain=.02,drift=0)
    elif case=='dim':e['cloud_sigma']=.6
    elif case!='event':raise ValueError(case)
    return c
def series(w):
    state=np.zeros(w.n);washed=np.zeros(w.n,bool);truth=[];obs=[];kf=[];sd=[];f=Filter(w.n)
    for k in range(w.d):
        state=w.advance(state,k,washed)
        z=(1-state)*w.scale[k];x,s=f.step(z,washed,w.reset[k],w.cfg['dust']['residual'])
        truth.append(1-state);obs.append(z);kf.append(x);sd.append(s)
    return tuple(np.asarray(v) for v in (truth,obs,kf,sd))
def build():
    out=[]
    for seed in range(1200,1220):
        case=['ordinary','event','missing','dim'][seed%4]
        t,z,_,_=series(World(scenario(seed,case)))
        x=windows(features(z[None])[0])[:,1:].reshape(-1,7,2)
        out.append((x,t[:,1:].flatten()))
    np.savez('data/v3/fit.npz',x=np.concatenate([v[0] for v in out]),y=np.concatenate([v[1] for v in out]))
def metrics(y,p,width):
    e=(p-y)*100
    return dict(n=len(y),mae=np.mean(abs(e)),bias=e.mean(),rmse=np.sqrt(np.mean(e**2)),coverage=np.mean(abs(e)<=width*100),width_pp=200*np.mean(width))
def score(group):
    net=Ensemble()
    if group=='cal':
        seeds=range(1300,1310);cases=['ordinary']
    else:
        seeds=range(1400,1410);cases=['ordinary','dust','missing','drift','gain','dim']
    out={};shards=[]
    for case in cases:
        frames=[]
        for seed in seeds:
            w=World(scenario(seed,case));t,z,x,s=series(w)
            a,b=net.predict(windows(features(z[None])[0])[:,1:].reshape(-1,7,2))
            frames.append(pd.DataFrame(dict(seed=seed,case=case,day=np.arange(w.d).repeat(w.n-1),row=np.tile(np.arange(1,w.n),w.d),target=t[:,1:].flatten(),kf=x[:,1:].flatten(),kf_sd=s[:,1:].flatten(),gru=a,gru_sd=b)))
        v=pd.concat(frames);shards.append(v)
        if group=='cal':
            q={k:float(np.quantile(abs(v[k]-v.target)/v[k+'_sd'],.95,method='higher')) for k in ['kf','gru']}
            write(ROOT/'v3/bands.json',q)
        q=json.loads((ROOT/'v3/bands.json').read_text())
        def report(a):return {k:metrics(a.target.values,a[k].values,q[k]*a[k+'_sd'].values) for k in q}
        out[case]=dict(total=report(v),seeds={str(k):report(g) for k,g in v.groupby('seed')})
        print(case,out[case]['total'],flush=True)
    pd.concat(shards).to_parquet(f'data/v3/{group}.parquet',index=False)
    write(f'runs/v3/{group}.json',out)
if __name__=='__main__':
    if sys.argv[1]=='build':build()
    else:score(sys.argv[1])
