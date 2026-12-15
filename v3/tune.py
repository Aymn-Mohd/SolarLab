from solar.control import *
results=[]
for seed in range(1510,1515):
    for t in [.01,.025,.05,.075]:
        c=scenario(seed,'event',40);c['service']['threshold']=t;w=World(c)
        results.append([seed,t,run(w,'threshold')['net_kwh']])
a=pd.DataFrame(results,columns=['seed','threshold','net_kwh']);a.to_csv('runs/v3/tune.csv',index=False)
s=a.groupby('threshold').net_kwh.mean()
print(s);write('v3/tuning.json',dict(threshold=float(s.idxmax())))
