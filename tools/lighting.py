"""Same pose, noon-trained image model, withheld morning and afternoon."""
import json,sys,subprocess
from pathlib import Path
import pandas as pd
D=Path('data/v1/100/dry');R=Path('runs/v1')
rows=[]
for hour in (9,12,15):
    f=D/f'none-45-{hour}'
    if hour!=12:subprocess.run([sys.executable,'tools/crops.py',str(f)],check=True)
    crop=pd.read_parquet(f/'crops.parquet')
    for row in crop[crop.frame==8].itertuples():
        pred=float(subprocess.check_output(['.train/bin/python','tools/cnn.py','predict',row.file],text=True))
        rows.append(dict(hour=hour,panel=row.panel,sr=row.sr,pred=pred,abs_pp=100*abs(row.sr-pred)))
x=pd.DataFrame(rows);x.to_csv(R/'lighting.csv',index=False)
print(x.groupby('hour').abs_pp.mean())
