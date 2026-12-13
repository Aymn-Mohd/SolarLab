"""A process boundary for trusted local models, not an OS security sandbox."""
import sys,os,json,importlib,inspect,pickle,time,traceback
def main():
    out=sys.stdout
    sys.stdout=sys.stderr
    def send(obj):print(json.dumps(obj,allow_nan=False),file=out,flush=True)
    name,attr=sys.argv[1].split(':')
    target=getattr(importlib.import_module(name),attr)
    model=target() if inspect.isclass(target) else target
    config=json.loads(sys.argv[2])
    if hasattr(model,'load'):model.load(config)
    send({'ready':True})
    while True:
        try:obs=pickle.load(sys.stdin.buffer)
        except EOFError:break
        try:
            if obs is None:
                if hasattr(model,'reset'):model.reset()
                send({'reset':True});continue
            t=time.monotonic()
            result=getattr(model,'predict',model)(obs)
            send(dict(output=result,inference_ms=(time.monotonic()-t)*1000))
        except Exception as exc:send(dict(error=repr(exc)[:300]))
if __name__=='__main__':main()
