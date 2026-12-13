from image_net import *
from predict import infer
def test_numpy_cnn():
    files=sorted(Path('runs/v1/first/crops').glob('*.png'))
    ck=t.load(R/'cnn.pt',map_location='cpu')
    model.load_state_dict(ck['model']);model.eval()
    with t.no_grad():target=model(t.from_numpy(np.stack([tensor(x) for x in files]))).numpy()
    got=infer(files,{k:v.numpy() for k,v in model.state_dict().items()})
    np.testing.assert_allclose(target,got,atol=1e-5,rtol=0)
    print('max absolute error',float(np.max(abs(got-target))))
if __name__=='__main__':test_numpy_cnn()
