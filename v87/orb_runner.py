"""Inactivity watchdog for an owned ORB child, including Shutdown/GBA."""
from pathlib import Path
import subprocess,time,sys
def watch(command,dst,log,timeout,idle=60,poll=.5):
    start=progress=time.monotonic()
    previous=-1
    path=dst/'pred.txt'
    with subprocess.Popen(command,cwd=dst,stdout=log,stderr=log) as child:
        while child.poll() is None:
            now=time.monotonic()
            size=path.stat().st_size if path.exists() else 0
            if size!=previous:progress=now;previous=size
            hold=Path('runs/usage-hold/PAUSED').exists()
            if hold or now-start>timeout or now-progress>idle:
                child.kill();child.wait()
                print('usage hold' if hold else 'watchdog timeout',size,file=log,flush=True)
                return 75 if hold else 124
            time.sleep(poll)
        return child.returncode

def run(up,mode,seq,dst,log,timeout):
    fast='--fast-orb' in sys.argv
    if fast:
        import os
        os.environ['LD_LIBRARY_PATH']=str(up/'Thirdparty/DBoW2/lib')+':'+os.environ.get('LD_LIBRARY_PATH','')
    base=Path('.local/v87').resolve() if fast else up
    cmd=[base/'track',base/('ORB.bin' if fast else 'Vocabulary/ORBvoc.txt'),'camera.yaml',mode,seq.resolve(),'pred.txt']
    if fast:return watch(cmd,dst,log,timeout)
    try:return subprocess.run(cmd,cwd=dst,stdout=log,stderr=log,timeout=timeout).returncode
    except subprocess.TimeoutExpired:return 124
