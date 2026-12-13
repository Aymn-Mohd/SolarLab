"""Portable reader. Truth is always an explicit opt-in."""
from pathlib import Path
import numpy as np,pandas as pd,json,zipfile,io
from PIL import Image
from .core import digest
class Dataset:
    def __init__(self,path):
        self.path=Path(path);self.splits=pd.read_csv(self.path/'splits.csv')
        self.sequences=pd.read_csv(self.path/'sequences.csv')
        if self.splits.seed.duplicated().any() or self.splits.seed.min()<5:raise ValueError('invalid split')
    def power(self,seed,*,truth=False):
        if seed not in set(self.splits.seed):raise ValueError('unknown parent')
        root=self.path/'power'/str(seed)
        return pd.read_parquet(root/('truth.parquet' if truth else 'sensors.parquet'))
    def directory(self,sequence):
        if sequence not in set(self.sequences.sequence):raise ValueError(sequence)
        return self.path/'images'/sequence.replace('/','_')
    def frame(self,sequence,index):
        root=self.directory(sequence)
        with zipfile.ZipFile(root/'sensors.zip') as z:
            read=lambda suffix: z.read(f'{index:04}'+suffix)
            return dict(rgb=np.asarray(Image.open(io.BytesIO(read('.png')))),depth=np.load(io.BytesIO(read('.depth.npy')),allow_pickle=False),mask=np.load(io.BytesIO(read('.mask.npy')),allow_pickle=False),meta=json.loads(read('.json')))
    def crop(self,sequence,index):
        root=self.directory(sequence);c=pd.read_parquet(root/'crops.parquet').iloc[index]
        with zipfile.ZipFile(root/'sensors.zip') as z:return np.asarray(Image.open(io.BytesIO(z.read(c.member))))
    def paired(self,sequence,*,truth=False):
        root=self.directory(sequence);c=pd.read_parquet(root/'crops.parquet')
        keys=['seed','layout_hash','scenario','policy','row','time']
        for use in ([False,True] if truth else [False]):
            c=c.merge(self.power(int(c.seed.iloc[0]),truth=use),on=keys,how='left',validate='many_to_one',indicator=True)
            if not (c.pop('_merge')=='both').all():raise ValueError('orphan')
        return c
    def verify(self):
        for line in (self.path/'manifest.sha256').read_text().splitlines():
            expected,name=line.split('  ',1)
            if digest(self.path/name)!=expected:raise ValueError(name)
        return True
