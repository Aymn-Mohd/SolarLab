"""One Odometry → TUM converter for recorded and external estimates."""
import sys
from .nav import tum,enu
from .bridge import Stage,SENSOR,rclpy,NavSatFix,Odometry
from pathlib import Path
def main():
    root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
    rclpy.init();node=Stage('solarlab_tum')
    def fix(m):
        msg=enu(m)
        if msg is not None:node.send('fix_enu',msg)
    node.create_subscription(NavSatFix,'/solarlab/gnss',fix,SENSOR)
    files={}
    for p in ['gt=/solarlab/gt/odom','wheel=/solarlab/wheel','ekf=/odometry/filtered',*sys.argv[2:]]:
        name,topic=p.split('=',1)
        if not name.isidentifier():raise ValueError(name)
        f=files[name]=(root/(name+'.tum')).open('x')
        node.create_subscription(Odometry,topic,lambda m,f=f:tum(f,m),SENSOR)
    try:rclpy.spin(node)
    except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):pass
    finally:
        for f in files.values():f.close()
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
if __name__=='__main__':main()
