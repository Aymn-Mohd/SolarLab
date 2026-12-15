from solar.io import *
import zipfile
root=Path('data/v3/native')
dest=Path('data/v3/native-example.zip')
folder=root/'weekly-46-12'
a=pd.read_parquet(folder/'crops.parquet')
a['file']=a.file.map(lambda f:str(Path(f).relative_to(root)))
a['texture']=a.texture.map(lambda f:str(Path(f).relative_to(root.resolve())))
assert a.p_meas_w.isna().sum()==122 and set(a[a.p_meas_w.isna()].row)=={4,5}
snapshot=json.loads((folder/'snapshot.json').read_text())
for s in snapshot['states']:s['texture']=str(Path(s['texture']).relative_to(root.resolve()))
with zipfile.ZipFile(dest.with_suffix('.tmp'),'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for f in sorted(root.rglob('*')):
        if not f.is_file():continue
        name=str(f.relative_to(root))
        if f.name=='crops.parquet':z.writestr(name,a.to_parquet(index=False))
        elif f.name=='snapshot.json':z.writestr(name,json.dumps(snapshot))
        else:z.write(f,name,compress_type=zipfile.ZIP_STORED if f.suffix=='.png' else zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(dest.with_suffix('.tmp')) as z:
    assert z.testzip() is None and all(f in z.namelist() for f in a.file)
dest.with_suffix('.tmp').replace(dest)
print(digest(dest),dest,flush=True)
