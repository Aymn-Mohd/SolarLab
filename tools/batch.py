from tools.snap import *
import subprocess
group=sys.argv[1]
seeds={'dev':[100],'train':[200,201,202],'validation':[300,301]}[group]
folders=[]
for seed in seeds:
    for day in [44,45,60]:
        folder=D/str(seed)/'dry'/f'none-{day}-12'
        if (folder/'.done').exists():continue
        folders.append(snap(seed,day))
if group=='dev':
    for day in [45,46]:
        folder=snap(100,day,'night')
        if not (folder/'.done').exists():folders.append(folder)
if folders:
    subprocess.run(['bash','private.sh','bash','monitor.sh',group+'-visual',str(folders[0].resolve()),'full',*[str(f.resolve()) for f in folders[1:]]],check=True)
    for folder in folders:
        assert json.loads((folder/'render.json').read_text())['count']==len(json.loads((folder/'snapshot.json').read_text())['poses'])
        subprocess.run([sys.executable,'tools/crops.py',str(folder)],check=True)
        save(folder/'.done',dict(success=True))
