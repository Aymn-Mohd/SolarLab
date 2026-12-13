"""Extra time-of-day stress set. Only run after the frozen MVP."""
from tools.snap import *
import time,subprocess,shutil,datetime
from zoneinfo import ZoneInfo
days=[10,25,44,45,52,60,85,110]
deadline=datetime.datetime(2026,12,15,15,tzinfo=ZoneInfo('Asia/Dubai')).timestamp()
state=R/'expansion.json'
status=json.loads(state.read_text()) if state.exists() else dict(seconds=0,completed=[],crops=0)
def mark(**items):
    status.update(items)
    save(state,status)
def batch(seed):
    folders=[]
    for day in days:
        for hour in [9,12,15]:
            dest=D/str(seed)/'dry'/f'none-{day}-{hour}'
            if (dest/'.done').exists():continue
            if not (dest/'render.json').exists():snap(seed,day,hour=hour)
            folders.append(dest)
    return folders
def execute():
    subprocess.run(['sha256sum','-c',str(R/'freeze.sha256')],check=True)
    assert (R/'cnn-validation.json').exists()
    for seed in [200,300,201,301,202]:
        paths=batch(seed)
        for i in range(0,len(paths),3):
            chunk=paths[i:i+3]
            todo=[f for f in chunk if not (f/'render.json').exists()]
            if time.time()>deadline-600 or status['seconds']>18*3600 or shutil.disk_usage(D).free<25*2**30:
                mark(stage='budget stop');return
            if todo:
                tag=f'extra-{seed}-{todo[0].name}'
                print('render',tag,flush=True)
                start=time.time();mark(stage=tag)
                try:
                    subprocess.run(['bash','private.sh','bash','monitor.sh',tag,str(todo[0].resolve()),'full',*[str(f.resolve()) for f in todo[1:]]],check=True)
                finally:mark(seconds=status['seconds']+time.time()-start)
                peak=pd.read_csv(R/(tag+'.csv'),header=None)[1].max()
                if peak>7*1024:raise RuntimeError('VRAM above limit, regenerate smaller farm')
            for folder in chunk:
                assert json.loads((folder/'render.json').read_text())['count']==len(json.loads((folder/'snapshot.json').read_text())['poses'])
                subprocess.run([sys.executable,'tools/crops.py',str(folder)],check=True)
                c=pd.read_parquet(folder/'crops.parquet')
                h=pd.read_parquet(folder.parent/'hourly.parquet')
                c['time']=pd.to_datetime(c.timestamp,utc=True).dt.tz_convert('Asia/Dubai')
                j=c.merge(h,on=['seed','row','scenario','layout_hash','time','policy'],how='left',validate='many_to_one')
                assert len(c)>0 and np.allclose(j.sr,j.sr_true_y,atol=1e-12,rtol=0)
                save(folder/'.done',dict(crops=len(c)))
                mark(completed=status['completed']+[str(folder)],crops=status['crops']+len(c))
    mark(stage='complete')
if __name__=='__main__':execute()
