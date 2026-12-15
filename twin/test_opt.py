"""Isolated unit tests for twin sensor, bag filtering, frame I/O, bench, and model optimizations."""
import hashlib,json,tempfile,unittest
from pathlib import Path
import cv2,numpy as np
from twin.sensors import sense
from twin.bridge import Writer,make,topic
from twin.inspect_run import groups
from twin.models import ALLOWED,bag_observation
from twin.run import FrameWriter,dirs,save_frame
from twin.bench import ir,layout_for,rtx
from twin.examples import Flow,Hotspot,Nearest,Ratio

def _sample_state():
    c=dict(seed=100,width=1.134,length=2.278,columns=12,rows=6,pitch=6,tilt=25,air=25)
    l=layout_for(c)
    panels=[dict(id=f'r{i//12:03}_p{i%12:03}',sr=0.92-0.01*(i//12),temp=45.0,poa=800.0,dc=400.0,trans=0.85) for i in range(72)]
    s=dict(panels=panels,rows=[dict(row=j,sr=0.92-0.01*j,poa=800.0) for j in range(6)],sun=dict(elevation=55.0,azimuth=180.0),cloud=0.2,ac=20000.0,wh=5.0)
    return c,l,s

class TestTwinOptimizations(unittest.TestCase):
    def test_sensors_exact_digests(self):
        expected={
            0:'8e089d37c6ba0bb21fc01d65483607a722b537eccb2b9007097a0a2bb8aac7cb',
            1:'ac15650952636d6993fc05afc7ff4abe591005b9cf0dba4ba852091991d82cac',
            2:'53b84d76d2060f37c928fb93856de144241a753c94be5fc8e805c5b474e317e8',
        }
        c,l,s=_sample_state()
        cases=[
            (2.5,3.0,0.0,{}),
            (4.0,9.0,0.3,{'aligned':True,'landmarks':True,'noise_seed':2,'noise':0.02}),
            (0.0,0.0,1.57,{'elevation':15.0,'noise_seed':1,'noise':0.05}),
        ]
        for idx,(x,y,yaw,case) in enumerate(cases):
            s['rover']=dict(x=x,y=y,yaw=yaw,corridor=0,remaining=470.0,traveled=10.0)
            images,points,scan,obs=sense(s,c,l,idx,case)
            h=hashlib.sha256()
            for k in sorted(images):h.update(images[k].tobytes())
            h.update(points.tobytes());h.update(scan.tobytes())
            h.update(json.dumps(obs,sort_keys=True).encode())
            self.assertEqual(h.hexdigest(),expected[idx])

    def test_ir_exact_digests(self):
        expected={
            ('uav',20,0):'36f1f024d42fb0dcc97e8775ef0f697fa044300018150fc0059cc3f5dbaf1200',
            ('uav',20,10):'6a7160b42ac8955168c281a72f8753ff9d97dd0cdfd751652f6b1cf2d9428914',
            ('ugv',0.6,5):'742a833cc77eee688e429362c26aa3770fde2c738f9abfe7ca3b3b57e8b8c987',
        }
        for (view,alt,dt),digest in expected.items():
            arr=ir(dict(view=view,altitude=alt),52.3,dt,100)
            self.assertEqual(hashlib.sha256(arr.tobytes()).hexdigest(),digest)

    def test_rtx_lut_and_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            rgb=np.arange(16*12*3,dtype=np.uint8).reshape(12,16,3)
            depth=np.full((12,16),4.0,dtype=np.float32)
            for tag,ids,mask_vals in [
                ('lut',{'1':'/world/r002_p005/mesh','2':'/world/ground'},np.array([[0,1],[2,1]],dtype=np.int32)),
                ('fallback',{'70000':'/world/r001_p003/mesh'},np.array([[0,70000],[0,0]],dtype=np.int32)),
            ]:
                stem=str(p/tag)
                cv2.imwrite(stem+'.png',rgb[:,:,::-1])
                np.save(stem+'.depth.npy',depth)
                mask=np.zeros((12,16),dtype=np.int32);mask[:2,:2]=mask_vals
                np.save(stem+'.mask.npy',mask)
                (Path(stem+'.json')).write_text(json.dumps({'ids':ids}))
                out={}
                rtx(out,stem)
                np.testing.assert_array_equal(out['rgb'],rgb)
                expected_id=(2*12+5+1) if tag=='lut' else (1*12+3+1)
                self.assertEqual(int(out['instance'][0,1]),expected_id)
                self.assertEqual(int(out['semantic'][0,1]),2)
                self.assertEqual(int(out['semantic'][0,0]),0)

    def test_bag_topic_filter_and_frame_writer_equivalence(self):
        c,l,s=_sample_state()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            d1=root/'direct';d2=root/'buffered';dirs(d1);dirs(d2)
            w=Writer(d1/'bag')
            with FrameWriter(d2) as fw:
                for i in range(2):
                    ns=1802678400000000000+i*10**9
                    s['rover']=dict(x=1.5+i,y=3.0,yaw=0.0,corridor=0,remaining=475.0-i,traveled=float(i))
                    images,points,scan,obs=sense(s,c,l,i,{})
                    label=dict(row=1,corridor=0,along=s['rover']['x'])
                    msgs=make(ns,s,images,points,scan,obs,label)
                    hashes=w.write(msgs,ns)
                    save_frame(d1,i,ns,1000+i,s,images,points,obs,label,hashes,[])
                    save_frame(d2,i,ns,1000+i,s,images,points,obs,label,hashes,[],handles=fw)
            w.close()
            for fname in ('groundtruth.txt','rgb.txt','depth.txt','electrical.csv','frames.jsonl'):
                self.assertEqual((d1/fname).read_bytes(),(d2/fname).read_bytes(),fname)
            full=list(groups(d1))
            self.assertEqual(len(full),2)
            for keys in [('rgb',),('rgb','depth'),('lidar','imu'),('thermal',)]:
                subset=list(groups(d1,topics={topic(k) for k in keys}))
                self.assertEqual(len(subset),len(full))
                for (ns1,m1),(ns2,m2) in zip(full,subset,strict=True):
                    self.assertEqual(ns1,ns2)
                    self.assertEqual(set(m2),{topic(k) for k in keys})
                    o1=bag_observation(m1,ns1)
                    o2=bag_observation(m2,ns2,keys=keys)
                    self.assertEqual(set(o2),{'sim_ns',*keys})
                    for k in keys:
                        if isinstance(o1[k],np.ndarray):np.testing.assert_array_equal(o1[k],o2[k])
                        else:self.assertEqual(o1[k],o2[k])

    def test_example_models_exact(self):
        # Ratio
        ratio=Ratio()
        elec=[('r000_p000',40.,5.,200.,800.,40.),('string000',480.,5.,2400.,800.,40.),('string001',480.,4.5,2160.,800.,40.),('string002',480.,4.,1920.,800.,40.)]
        self.assertEqual(ratio.predict({'electrical':elec}),{'type':'sr','value':0.9})
        self.assertEqual(ratio.predict({'electrical':[('string000',0.,0.,0.,0.,25.),('string001',0.,0.,0.,0.,25.)]}),{'type':'sr','value':1.0})
        # Hotspot
        hs=Hotspot()
        for dt in (0,10):
            t=ir(dict(view='uav',altitude=20),50.0,dt,100)
            a=t.astype(float)/100
            ref=float(a.max()-np.median(a[248:264,312:328]))
            got=hs.predict({'thermal':t})
            self.assertEqual(got['contrast'],ref)
            self.assertEqual(got['value'],ref>1.0)
        # Nearest
        near=Nearest();near.reset()
        rng=np.random.default_rng(7)
        imgs=[rng.integers(0,255,(48,64,3),dtype=np.uint8) for _ in range(4)]
        for i in range(3):
            self.assertEqual(near.predict({'rgb':imgs[i],'database':True}),{'type':'row','index':i})
        q1=near.predict({'rgb':imgs[1],'database':False})
        self.assertEqual(q1,{'type':'row','index':1})
        self.assertEqual(near.predict({'rgb':imgs[3],'database':True}),{'type':'row','index':3})
        self.assertEqual(near.predict({'rgb':imgs[3],'database':False}),{'type':'row','index':3})
        # Flow
        fl=Flow();fl.reset()
        tex=rng.integers(0,255,(96,128,3),dtype=np.uint8)
        dep=np.full((96,128),10000,dtype=np.uint16)
        r0=fl.predict({'rgb':tex,'depth':dep})
        r1=fl.predict({'rgb':np.roll(tex,3,axis=1),'depth':dep})
        self.assertEqual(r0['type'],'pose')
        self.assertEqual(r1['type'],'pose')
        self.assertEqual(len(r1['xyz']),3)
        self.assertTrue(all(np.isfinite(r1['xyz'])))

if __name__=='__main__':
    unittest.main()
