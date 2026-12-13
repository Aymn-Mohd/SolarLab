import numpy as np

def trajectory(gt,est,mono=False):
    """Nearest unique match within 20 ms, Umeyama translation alignment and 1 m RPE."""
    x=np.atleast_2d(gt);y=np.atleast_2d(est)
    if len(x)<3 or len(y)<3:return dict(status='insufficient poses')
    if (np.diff(y[:,0])<=0).any():raise ValueError('non-monotonic estimates')
    right=np.searchsorted(y[:,0],x[:,0]).clip(0,len(y)-1)
    left=np.maximum(right-1,0)
    ids=np.where(abs(y[right,0]-x[:,0])<abs(y[left,0]-x[:,0]),right,left)
    ok=np.abs(x[:,0]-y[ids,0])<=.02
    if ok.sum()<3:return dict(status='insufficient matches')
    if len(set(ids[ok]))!=ok.sum():raise ValueError('duplicate timestamp association')
    matched=x[ok];estimated=y[ids[ok]]
    a,b=matched[:,1:4],estimated[:,1:4]
    A=a-a.mean(0);B=b-b.mean(0)
    if np.sum(B*B)<1e-14:return dict(status='degenerate trajectory',matched=len(a))
    u,d,v=np.linalg.svd(B.T@A)
    flip=np.array([1,1,np.sign(np.linalg.det(u@v))])
    scale=float((d*flip).sum()/(B*B).sum()) if mono else 1.
    aligned=B@(u*flip)@v*scale
    diff=aligned-A
    path=np.r_[0,np.linalg.norm(np.diff(a,axis=0),axis=1).cumsum()]
    residuals=[]
    for i,j in enumerate(np.searchsorted(path,path+1.-1e-7)):
        if j>=len(path):continue
        # Relative translations in starting yaw frames (planar UGV).
        def relative(poses):
            q=poses[i,4:8];yaw=2*np.arctan2(q[2],q[3]);co,si=np.cos(yaw),np.sin(yaw)
            return np.array([[co,si,0],[-si,co,0],[0,0,1]])@(poses[j,1:4]-poses[i,1:4])
        residuals.append(np.linalg.norm(relative(matched)-scale*relative(estimated))/(path[j]-path[i]))
    rms=lambda z:float(np.sqrt(np.mean(z**2)))
    return dict(status='ok',matched=len(a),ate_m=rms(np.linalg.norm(diff,axis=1)),along_m=rms(diff[:,0]),across_m=rms(diff[:,1]),rpe_per_m=rms(np.asarray(residuals)) if residuals else None,scale=scale)

def interval(values):
    a=np.array(values,dtype=float)
    rng=np.random.default_rng(0)
    draws=rng.choice(a,(2000,len(a)),replace=True).mean(1)
    return dict(mean=float(a.mean()),ci95=np.percentile(draws,[2.5,97.5]).tolist(),clusters=len(a))

def retrieval(db,queries,K):
    buckets={'correct':0,'right_row_wrong_position':0,'wrong_row':0}
    recalled=0
    for q,k in queries:
        if q[2]<0:continue
        if not 0<=k<len(db):raise ValueError('invalid retrieval')
        p=db[k];right=p[2]==q[2]
        close=np.linalg.norm(np.subtract(q[:2],p[:2]))<=2.
        recalled+=int(close)
        buckets['wrong_row' if not right else 'correct' if close else 'right_row_wrong_position']+=1
    n=sum(buckets.values())
    return dict(**buckets,n=n,wrr=buckets['wrong_row']/n,recall_at_1=recalled/n,chance=(K-1)/K)
