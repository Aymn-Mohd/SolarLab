import sys,os
from pathlib import Path
from isaacsim import SimulationApp
gui='--gui' in sys.argv
app=SimulationApp(dict(headless=not gui,multi_gpu=False))
import omni.usd,omni.timeline
from isaacsim.core.utils.viewports import set_camera_view
from pxr import UsdGeom
try:
 path=Path(sys.argv[1]).resolve()
 assert path.is_file() and omni.usd.get_context().open_stage(str(path))
 for _ in range(12):app.update()
 stage=omni.usd.get_context().get_stage()
 assert stage.GetPrimAtPath('/World/Rover/nav')
 set_camera_view(eye=[20,-11,14],target=[7,6,0])
 timeline=omni.timeline.get_timeline_interface();timeline.play()
 print('V8_STAGE_READY',path,stage.GetEndTimeCode(),flush=True)
 if gui:
  while app.is_running():app.update()
 else:
  for _ in range(20):app.update()
except BaseException:
 import traceback
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
