set -e
d=$PWD/runs/v5
.train/bin/python - "$d" <<'PY'
import torch,sys
torch.jit.trace(lambda x:x.mean(),torch.ones(1,3,8,8)).save(sys.argv[1]+'/mean.pt')
PY
.local/model5/bin/python - "$d" <<'PY'
import onnx as o,sys
h=o.helper
x=h.make_tensor_value_info("x",o.TensorProto.FLOAT,[1,3,'h','w'])
y=h.make_tensor_value_info("y",o.TensorProto.FLOAT,[])
m=h.make_model(h.make_graph([h.make_node("ReduceMean",["x"],["y"],keepdims=0)],"mean",[x],[y]),opset_imports=[h.make_opsetid("",17)],ir_version=9)
o.checker.check_model(m);o.save(m,sys.argv[1]+'/mean.onnx')
PY
for m in Torch:pt Onnx:onnx;do
 bin/solarlab eval --data data/v5/probe --model twin.examples:${m%:*} --weights "$d/mean.${m#*:}" |tee "$d/${m%:*}.json"
done
python3 - <<'PY'
import json
a,b=[json.load(open('runs/v5/'+m+'.json')) for m in ['Torch','Onnx']]
assert a['failed']==b['failed']==0 and abs(a['mae_pp']-b['mae_pp'])<.01
PY
