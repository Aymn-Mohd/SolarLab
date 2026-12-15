"""Compare geometric solar angles, irradiance, SAPM, PVWatts and energy to pvlib."""
import json, subprocess
import pandas as pd
import numpy as np
import pvlib as pv
js = """
import {Simulation,defaults} from './engine.js'
const data=[]
for(const date of ['2027-02-15','2027-06-21','2027-12-21']){
 for(const hour of [0,8,10,12,14,16,20]){
  const s=new Simulation({...defaults,date,hour,cover:0}).current
  data.push({ms:s.ms,...s.sun,...s.panels[13],ac:s.rows[1].ac})
 }
}
console.log(JSON.stringify(data))
"""
a = pd.DataFrame(json.loads(subprocess.check_output(['node','--input-type=module','-e',js])))
a.index = pd.to_datetime(a.ms,unit='ms',utc=True)
pos = pv.solarposition.get_solarposition(a.index,25.2,55.3)
err = {}
def check(k,x,y,tol):
    err[k]=float(np.max(abs(np.asarray(x)-np.asarray(y))))
    assert err[k]<tol,(k,err[k])
check('elevation_deg',pos.elevation,a.elevation,.05)
check('azimuth_deg',pos.azimuth,a.azimuth,.1)
zen = 90-a.elevation
sky = pv.clearsky.ineichen(zen,pv.atmosphere.get_relative_airmass(zen),4.5,dni_extra=a.extra)
poa = pv.irradiance.get_total_irradiance(25,180,zen,a.azimuth,sky.dni,sky.ghi,sky.dhi,albedo=.25).poa_global
temp = pv.temperature.sapm_cell(poa,25,2,**pv.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_glass'])
dc = pv.pvsystem.pvwatts_dc(poa,temp,570,-.0029)*a.sr
ac = pv.inverter.pvwatts(12*dc,6840,.96)
for key,v in [('dni',sky.dni),('dhi',sky.dhi),('poa',poa),('temp',temp),('dc',dc),('ac',ac)]:
    check(key,v,a[key],1e-8)
print(json.dumps(dict(samples=len(a),pvlib=pv.__version__,max_abs_error=err),indent=2))
