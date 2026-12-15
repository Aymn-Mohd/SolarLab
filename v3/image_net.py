from pathlib import Path
import torch as t,numpy as np,pandas as pd,json,sys
from PIL import Image
from torch import nn
R=Path('runs/v3');D=Path('data/v1')
t.manual_seed(498);t.set_num_threads(4)
class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers=nn.Sequential(nn.Conv2d(3,12,5,2,2),nn.ReLU(),nn.Conv2d(12,24,3,2,1),nn.ReLU(),nn.Conv2d(24,32,3,2,1),nn.ReLU(),nn.AdaptiveAvgPool2d(1),nn.Flatten(),nn.Linear(32,1))
    def forward(self,x):return 1-self.layers(x).flatten()
model=Model()
def tensor(f):
    with Image.open(f) as im:return np.array(im.convert('RGB').resize((64,64)),dtype='f').transpose(2,0,1)/255
