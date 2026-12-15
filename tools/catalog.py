from tools.power import *
import hashlib
rows=[];files=[];digests={}
for group,seeds in dict(dev=[100],train=[200,201,202],validation=[300,301]).items():
    for seed in seeds:
        for folder in sorted((D/str(seed)/'dry').glob('*')):
            if not (folder/'.done').exists(): continue
            if folder.name not in ['none-44-12','none-45-12','none-60-12','night-45-12','night-46-12']:continue
            a=pd.read_parquet(folder/'crops.parquet')
            labels=[json.loads(line) for line in (folder/'labels.jsonl').read_text().splitlines()]
            dur=json.loads((folder/'0228.json').read_text())['elapsed']
            b=sum(f.stat().st_size for f in folder.glob('0*'))
            for file in a.file:
                digest=hashlib.sha256(Path(file).read_bytes()).hexdigest()
                digests.setdefault(digest,set()).add(group)
                files.append([group,seed,file,digest])
            rows.append(dict(split=group,seed=seed,sequence=folder.name,frames=len(labels),crops=len(a),row_days=len(a.groupby(['row','timestamp'])),excluded=sum(len(l['panels']) for l in labels)-len(a),seconds=dur,bytes_per_frame=b/len(labels),sec_per_frame=dur/len(labels),sr_min=a.sr.min(),sr_max=a.sr.max()))
t=pd.DataFrame(rows)
t.to_csv(R/'sequences.csv',index=False)
pd.DataFrame(files,columns=['split','seed','file','sha256']).to_csv(R/'crop_manifest.csv',index=False)
save(R/'duplicates.json',dict(across_splits=[k for k,v in digests.items() if len(v)>1],total=len(files),unique=len(digests)))
print(t.groupby('split')[['frames','crops','row_days','excluded','seconds']].sum())
