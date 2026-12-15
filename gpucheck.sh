set -eu
export LD_LIBRARY_PATH=$PWD/.local/match
bash private.sh nvidia-smi -L
bash private.sh python3 -c 'import ctypes as c; assert c.CDLL("libcuda.so.1").cuInit(0)==0; assert c.CDLL("libnvidia-ml.so.1").nvmlInit_v2()==0;c.CDLL("libGLX_nvidia.so.0")'
