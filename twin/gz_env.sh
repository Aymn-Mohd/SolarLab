source "$(dirname "${BASH_SOURCE[0]}")/env.sh"
gzbase=$ROOT/.local/gazebo
gzlib=$gzbase/usr/lib/x86_64-linux-gnu
gzh=$gzbase/opt/ros/humble
export LD_LIBRARY_PATH=$gzlib:$gzlib/gazebo-11/plugins:$gzh/lib:$LD_LIBRARY_PATH
export GAZEBO_RESOURCE_PATH=$gzbase/usr/share/gazebo-11 GAZEBO_PLUGIN_PATH=$gzlib/gazebo-11/plugins:$gzh/lib
export SDF_PATH=$gzbase/usr/share/sdformat9/1.7:$gzbase/usr/share/sdformat9
export AMENT_PREFIX_PATH=$gzh:$AMENT_PREFIX_PATH PYTHONPATH=$gzh/local/lib/python3.10/dist-packages:$PYTHONPATH
export GAZEBO_MODEL_DATABASE_URI="" GAZEBO_MASTER_URI=http://127.0.0.1:11372 GAZEBO_IP=127.0.0.1 ROS_DOMAIN_ID=93
export PATH=$gzbase/usr/bin:$PATH
