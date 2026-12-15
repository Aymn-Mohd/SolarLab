set -e
source twin/env.sh
cd .local/v6
test -d livox || git clone --depth 1 https://github.com/Livox-SDK/livox_ros_driver2.git livox
git -C livox rev-parse HEAD
mkdir -p messages
cp -r livox/msg messages
cat >messages/CMakeLists.txt <<'END'
cmake_minimum_required(VERSION 3.8)
project(livox_ros_driver2)
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)
rosidl_generate_interfaces(${PROJECT_NAME} "msg/CustomPoint.msg" "msg/CustomMsg.msg" DEPENDENCIES std_msgs)
ament_export_dependencies(rosidl_default_runtime)
ament_package()
END
cat >messages/package.xml <<'END'
<package format="3"><name>livox_ros_driver2</name><version>1.0.0</version><description>Messages only</description><maintainer email="dev@localhost.local">dev</maintainer><license>MIT</license><buildtool_depend>ament_cmake</buildtool_depend><depend>std_msgs</depend><member_of_group>rosidl_interface_packages</member_of_group><export><build_type>ament_cmake</build_type></export></package>
END
cmake -S messages -B mb -DCMAKE_INSTALL_PREFIX="$PWD/minstall"
cmake --build mb -j3 --target install
export CMAKE_PREFIX_PATH="$PWD/minstall:$CMAKE_PREFIX_PATH" AMENT_PREFIX_PATH="$PWD/minstall:$AMENT_PREFIX_PATH"
sed -i '/pcl_ros/d' fast/CMakeLists.txt
if ! grep -q "find_package(tf2_ros" fast/CMakeLists.txt; then sed -i "/find_package(pcl_conversions/i find_package(tf2_ros REQUIRED)
" fast/CMakeLists.txt; sed -i "/^  pcl_conversions/i  tf2_ros" fast/CMakeLists.txt;fi
cmake -S fast -B fb -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PWD/finstall"
cmake --build fb -j2 --target install
