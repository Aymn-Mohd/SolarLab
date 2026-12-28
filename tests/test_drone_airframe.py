"""Geometry checks independent of Isaac and pxr."""
from itertools import combinations

import numpy as np
import pytest

from maps.config_schema import load_config
from maps.drone.airframe import MATERIALS, build, hubs


@pytest.fixture(scope='module')
def cfg():
    return load_config('configs/solarlab_drone.yaml').robot


@pytest.fixture(scope='module')
def parts(cfg):
    return build(cfg)


def test_watertight(parts):
    assert len(parts) >= 70
    assert len({(p.group,p.name) for p in parts}) == len(parts)
    for p in parts:
        assert p.material in MATERIALS
        assert np.isfinite(p.points).all()
        if p.uv is not None:
            assert p.uv.shape == (len(p.points),2)
            assert np.isfinite(p.uv).all()
        a,b,c=p.points[p.faces].transpose(1,0,2)
        normal=np.cross(b-a,c-a)
        assert np.all(np.linalg.norm(normal,axis=1)>1e-15),p.name
        assert np.sum(normal*a)>0,p.name
        n=len(p.points)
        i,j=p.faces.ravel(),np.roll(p.faces,-1,axis=1).ravel()
        assert np.array_equal(np.sort(i*n+j),np.sort(j*n+i)),p.name
        assert len(np.unique(i*n+j))==len(i),p.name


def test_envelope(cfg,parts):
    assert sum(p.mass_kg for p in parts)==pytest.approx(cfg.mass_kg,rel=.01)
    centers=hubs(cfg)
    points=np.vstack([p.points+centers.get(p.group,(0,0,0)) for p in parts if not p.name.startswith('lidar_')])
    assert np.ptp(points[:,2])<=cfg.dimensions.height_m
    radius=cfg.dimensions.rotor_radius_m
    for group in centers:
        blades=[p.points for p in parts if p.group==group and p.name.startswith('blade')]
        assert len(blades)==3
        assert np.linalg.norm(np.vstack(blades)[:,:2],axis=1).max()==pytest.approx(radius,abs=.00025)
    # The profile's nominal 460 mm is between the two physically possible
    # measurements. Preserve the hub coordinates and seven-inch propellers.
    width=np.ptp(list(centers.values()),axis=0)[:2]+2*radius
    assert np.allclose(width,.411145,atol=.0001)
    assert 2*(cfg.dimensions.arm_length_m+radius)==pytest.approx(.5078)


def test_full_rotation(cfg,parts):
    centers=hubs(cfg)
    radius=cfg.dimensions.rotor_radius_m+.00025
    for a,b in combinations(centers.values(),2):
        assert np.linalg.norm(np.subtract(a,b))>2*radius
    for key,hub in centers.items():
        blades=[p.points for p in parts if p.group==key and p.name.startswith('blade')]
        low=np.vstack(blades)[:,2].min()+hub[2]
        for p in parts:
            if p.group!='body' or p.points[:,2].max()<low:
                continue
            # Distance to the closest point of each bounding rectangle
            # conservatively bounds the swept volume for every angle.
            delta=p.points[:,:2]-hub[:2]
            assert np.linalg.norm(np.clip([0,0],delta.min(0),delta.max(0)))>radius,p.name


def test_pitch(cfg,parts):
    for key,spin in zip(cfg.drive.rotors,cfg.drive.spin_dirs):
        for p in parts:
            if p.group!=key or not p.name.startswith('blade'):
                continue
            rings=p.points[:-2].reshape(-1,32,3)
            radial=rings.mean(1)
            tangent=np.cross([0,0,spin],radial)
            chord=rings[:,0]-rings[:,16]
            assert np.all((tangent*chord).sum(1)*chord[:,2]>0)


def test_sensors(cfg,parts):
    by_name={p.name:p for p in parts if p.group=='body'}
    for name,sensor in [('D455',cfg.sensors.camera),('TF_Luna',cfg.sensors.altimeter),
                        ('OV9281',cfg.sensors.downward_camera)]:
        assert np.allclose(by_name[name].points.mean(0),sensor.xyz)
    angle=np.radians(cfg.sensors.camera.pitch_deg)
    look=np.array([np.cos(angle),0,np.sin(angle)])
    for name in ('D455_shell','D455_glass','yoke0','yoke2'):
        assert ((by_name[name].points-cfg.sensors.camera.xyz)@look).max()<0


def test_repeatable(cfg,parts):
    for a,b in zip(parts,build(cfg),strict=True):
        assert (a.name,a.group,a.material,a.mass_kg)==(b.name,b.group,b.material,b.mass_kg)
        for field in ('points','faces','normals','uv'):
            assert np.array_equal(getattr(a,field),getattr(b,field))


def test_data_lead(parts):
    body={p.name:p.points for p in parts if p.group=='body'}
    for point,name in zip(body['data_lead'][-2:],('D455_jack','computer')):
        assert np.all(point>=body[name].min(0))
        assert np.all(point<=body[name].max(0))


def test_lidar(parts,cfg):
    body={p.name:p.points for p in parts if p.group=='body'}
    expected=getattr(getattr(cfg.sensors,'lidar',None),'xyz',(0,0,.115))
    assert np.allclose(body['lidar_optical_center'].mean(0),expected)
    assert body['lidar_bridge'][:,2].min()>max(
        v[:,2].max() for k,v in body.items() if k.startswith(('tail','belt','buckle','battery')))
    assert np.allclose(np.ptp(body['lidar_base'],axis=0)[:2],.065)
    assert np.isclose(body['lidar_window'][:,2].max()-body['lidar_base'][:,2].min(),.060)
