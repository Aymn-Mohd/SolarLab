import argparse
from pathlib import Path
def main():
    p=argparse.ArgumentParser(prog='solarlab')
    q=p.add_subparsers(dest='op',required=True)
    t=q.add_parser('twin')
    for flag in ('compact-recording','no-cdr-hashes','headless','large-mcap','fast-discovery'):
        t.add_argument('--'+flag,action='store_true')
    t.add_argument('--export-loose',action=argparse.BooleanOptionalAction,default=None)
    t.add_argument('--hours',required=True,type=float)
    g=t.add_mutually_exclusive_group()
    g.add_argument('--speed',type=float,default=1.)
    g.add_argument('--realtime',action='store_true')
    t.add_argument('--seed',type=int,default=100)
    t.add_argument('--site',choices=['dubai'],default='dubai')
    t.add_argument('--period',type=float,default=10.)
    t.add_argument('--rtx-route',choices=['native','compact'])
    t.add_argument('--render',choices=['analytic','isaac'],default='analytic')
    t.add_argument('--sensor-rate',type=int,choices=[10,20,50,100])
    t.add_argument('--chunk',type=int,default=120)
    t.add_argument('--reserve-gb',type=float,default=10)
    t.add_argument('--resume',action='store_true')
    t.add_argument('--out',type=Path,default=Path('data/v5/twin'))
    for k in ['weather','config','calibration']:t.add_argument('--'+k,type=Path)
    for name in ['eval','bench','audit','replay','monitor']:q.add_parser(name)
    for name in ['twin','bench','eval']:
        sub=q.choices[name]
        sub.add_argument('--model',required=name!='twin')
        sub.add_argument('--timeout',type=float,default=2.)
        sub.add_argument('--device',default='cpu')
        sub.add_argument('--weights',type=Path)
    for name in ['eval','audit','monitor']:q.choices[name].add_argument('--data',type=Path,required=True)
    q.choices['replay'].add_argument('--fast-discovery',action='store_true')
    q.choices['replay'].add_argument('bag',type=Path)
    q.choices['replay'].add_argument('--speed',type=float,default=1)
    q.choices['eval'].add_argument('--mono',action='store_true')
    b=q.choices['bench']
    b.add_argument('--exp',choices=['e1a','e1b','e2','e3'],required=True)
    b.add_argument('--seeds',required=True)
    b.add_argument('--profile',choices=['compact','native'],default='compact')
    b.add_argument('--backend',choices=['analytic','gazebo'],default='gazebo')
    b.add_argument('--mono',action='store_true')
    b.add_argument('--noise-seed',type=int,choices=[0,1,2],default=0)
    b.add_argument('--out',type=Path,default=Path('data/v5/bench'))
    a=p.parse_args()
    if a.op=='twin':
        from .run import run
        run(a)
    elif a.op=='bench':
        from .bench import bench
        bench(a)
    elif a.op=='eval':
        from .models import evaluate
        evaluate(a)
    else:
        from . import inspect_run
        getattr(inspect_run,a.op)(a)
if __name__=='__main__':main()
