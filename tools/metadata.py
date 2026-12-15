from tools.power import *
import platform,subprocess
def version(cmd):return subprocess.check_output(cmd.split(),text=True).strip()
save(R/'versions.json',dict(system=platform.platform(),host=platform.node(),cpu=platform.python_version(),git=version('git rev-parse HEAD'),isaac='5.1.0 standalone Python 3.11',gpu=version('bash private.sh nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv'),packages={k:Path('experiments/v1',k+'.txt').read_text().splitlines() for k in ['cpu','train']}))
cam=cfg['camera'];fx=cam['width']/2/math.tan(math.radians(cam['hfov']/2))
save(R/'camera.json',dict(K=[[fx,0,cam['width']/2],[0,fx,cam['height_px']/2],[0,0,1]],distortion=[0]*5,profile=cam,model='pinhole, nominal USD aperture 20',frame='TUM optical +X right +Y down +Z forward in ENU',exposure='RTX histogram disabled, default fixed tone mapping, default WB',illumination='no haze, sun intensity 3 DNI, dome 2 DHI',base='x y 0 yaw about +Z, mount counter-yaw, 20 degrees upward',timing='fixed solar time while mission seconds advance'))
