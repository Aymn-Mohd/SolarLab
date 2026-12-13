import argparse
from .io import *
def main():
    p=argparse.ArgumentParser(prog='solar')
    p.add_argument('command',choices=['run','verify','snapshot','import-log'])
    p.add_argument('path',type=Path);p.add_argument('--config',type=Path,default=ROOT/'v3/farm.yaml')
    p.add_argument('--seed',type=int);p.add_argument('--policy',choices=POLICIES,default='weekly')
    p.add_argument('--day',type=int,default=45);p.add_argument('--hour',type=int,default=12)
    p.add_argument('--log',type=Path)
    args=p.parse_args();c=yaml.safe_load(args.config.read_text())
    if args.seed is not None:c['seed']=args.seed
    if args.command=='run':print(export(c,args.policy,args.path))
    if args.command=='verify':print(reload(args.path))
    if args.command=='snapshot':
        from .adapter import snapshot
        print(snapshot(args.path,args.policy,args.day,args.hour))
    if args.command=='import-log':
        from .hardware import ingest
        print(ingest(args.log,c,args.path))
if __name__=='__main__':main()
