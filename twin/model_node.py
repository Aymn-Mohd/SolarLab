"""Standalone ROS model runner. Launch in the same domain as a twin or replay."""
import argparse
from .models import Live,ALLOWED,rclpy
from pathlib import Path
from std_srvs.srv import Trigger
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model',required=True)
    p.add_argument('--device',default='cpu')
    p.add_argument('--weights',type=Path)
    p.add_argument('--timeout',type=float,default=2.)
    a=p.parse_args()
    rclpy.init();live=Live(a)
    def reset(req,res):
        live.cache.clear()
        res.success='error' not in live.plugin.call(None)
        return res
    live.node.create_service(Trigger,'~/reset',reset)
    try:
        while rclpy.ok():
            rclpy.spin_once(live.node,timeout_sec=.2)
            for ns,m in list(live.cache.items()):
                if live.node.active() and len(m)==len(ALLOWED):live.emit(ns)
    except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):pass
    finally:
        live.close()
        if rclpy.ok():rclpy.shutdown()
if __name__=='__main__':main()
