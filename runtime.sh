set -ex
cd .local
v=580.178.04
curl -fL --retry 2 -o nv.run https://download.nvidia.com/XFree86/Linux-x86_64/$v/NVIDIA-Linux-x86_64-$v.run
sh nv.run --extract-only --target nv
cd nv
for f in *.so.$v; do ln -sf "$f" "${f%.$v}.1"; done
ln -sf libGLX_nvidia.so.$v libGLX_nvidia.so.0
LD_LIBRARY_PATH=$PWD nvidia-smi
