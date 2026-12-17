"""Session-only USD dust points and optional Open-Meteo live weather. Never alter the captured stage or source material."""
import subprocess,json,os,atexit,tempfile,time
from pathlib import Path
from pxr import UsdGeom,Gf,Vt
import numpy as np
class Native:
    def __init__(self,stage,key,site,args):
        self.site=site;self.key=key;self.stage=stage;self.frame=-1
        self.use_live=bool(getattr(args,'live_weather',False))
        self.live_hour=getattr(args,'live_hour',None)
        self.live_snap=None;self.live_file=None;self.last_live_fetch=0.0
        self.effective_aod=float(args.aod);self.last_el=45.0
        mode=args.weather or ('dust' if args.out else 'live')
        self.live=mode=='live'
        if args.out and self.live:raise ValueError('Use a frozen dust, wash or clean state for capture')
        live_arg='-'
        if self.use_live:
            try:
                from maps.live_weather import fetch_live_weather
                self.live_snap=fetch_live_weather(key,live_hour=self.live_hour)
                self.last_live_fetch=time.monotonic()
                fd,tmp_path=tempfile.mkstemp(prefix=f'solarlab_live_{key}_',suffix='.json')
                os.close(fd)
                self.live_file=Path(tmp_path)
                self.live_file.write_text(json.dumps(self.live_snap))
                live_arg=str(self.live_file)
                a=self.live_snap['active']
                self.effective_aod=float(a['aod'])
                self.hour=int(a['hour'])
                print(
                    f"LIVE_WEATHER {key} ({self.live_snap['site_name']}) | {self.live_snap['source']} | "
                    f"mode={self.live_snap['mode']} time={a['time']} {self.live_snap['tz_abbr']} | "
                    f"T={a['temp_c']}C RH={a['rh_pct']}% Cloud={a['cloud_pct']}% Wind={a['wind_mps']}m/s "
                    f"Rain={a['rain_mm_h']}mm/h AOD={a['aod']} Dust={a['dust_ug_m3']}ug/m3 | "
                    f"Sun el={a['sun']['elevation']}deg az={a['sun']['azimuth']}deg DNI={a['dni_w_m2']} DHI={a['dhi_w_m2']} W/m2",
                    flush=True,
                )
            except Exception as exc:
                print(f'LIVE_WEATHER_WARN {key}: fetch failed ({exc}); falling back to manual args',flush=True)
                self.use_live=False
        if not self.use_live:
            self.hour=int(args.hour)
        cmd=['/usr/bin/node','maps/runtime.mjs',args.inputs,key,mode,str(args.out or '-'),args.hour,args.cloud,args.wind,args.aod,args.rain,live_arg]
        self.proc=subprocess.Popen(list(map(str,cmd)),env={'PATH':'/usr/bin:/bin'},stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        atexit.register(self.close)
        self.cloud=UsdGeom.Points.Define(stage,'/World/Parcels')
        self.cloud.CreateDisplayColorAttr([(.65,.43,.19)])
        self.root='/World/'+key
        sky=stage.GetPrimAtPath(self.root+'/Sky')
        raw_sky=sky.GetAttribute('inputs:intensity').Get() if (sky and sky.GetAttribute('inputs:intensity')) else None
        self._base_sky=float(raw_sky) if raw_sky is not None else 1000.0
        clean=stage.GetPrimAtPath(self.root+'/Coating_clean/map')
        if clean:
            value=clean.GetAttribute('inputs:file').Get()
            for obj in stage.GetPrimAtPath(self.root).GetChildren():
                if obj.GetName().startswith('Coating_'):
                    obj.GetChild('map').GetAttribute('inputs:file').Set(value)
        self.update(0)
    def close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close();self.proc.wait(timeout=10)
        if self.live_file and self.live_file.exists():
            try:self.live_file.unlink()
            except OSError:pass
    def _apply_lighting(self,d):
        self.last_el=float(d['el'])
        sun=self.stage.GetPrimAtPath(self.root+'/Sun')
        if sun:
            sun.GetAttribute('inputs:intensity').Set(2200.0*float(d['beam']))
            sun.GetAttribute('xformOp:rotateXYZ').Set(Gf.Vec3f(90.0-float(d['el']),0.0,180.0-float(d['az'])))
        sky=self.stage.GetPrimAtPath(self.root+'/Sky')
        if not sky:return
        if self.key=='agri':
            low_sun=(float(d['el'])<18.0) if self.use_live else (self.hour<=7 or self.hour>=17)
            hdri='sunset_meadow_path_4k.exr' if low_sun else 'farm_field_4k.exr'
            p=Path('data/maps/assets/agri_v2')/hdri
            if p.exists():
                sky.GetAttribute('inputs:texture:file').Set(str(p.resolve()))
                base_i=900.0 if low_sun else 1000.0
            else:
                base_i=self._base_sky
        else:
            base_i=self._base_sky
        if float(d['el'])<=0.0:
            # Subtle moonlit ambient in live night mode so the rover remains faintly legible while PV power stays 0 W.
            sky.GetAttribute('inputs:intensity').Set(18.0 if self.use_live else 0.0)
        elif self.use_live:
            cl=float(d.get('cloud',0.0))
            el_scale=min(1.0,max(0.20,float(d['el'])/20.0))
            sky.GetAttribute('inputs:intensity').Set(base_i*el_scale*max(0.28,1.0-0.55*cl))
        elif self.key=='agri':
            sky.GetAttribute('inputs:intensity').Set(base_i)
    def _refresh_live(self):
        try:
            from maps.live_weather import fetch_live_weather
            self.live_snap=fetch_live_weather(self.key,live_hour=self.live_hour)
            self.last_live_fetch=time.monotonic()
            self.live_file.write_text(json.dumps(self.live_snap))
            a=self.live_snap['active']
            self.effective_aod=float(a['aod']);self.hour=int(a['hour'])
            print(f'LIVE:{self.live_file}',file=self.proc.stdin,flush=True)
            d=json.loads(self.proc.stdout.readline());assert d['hash']==self.site.hash
            d.pop('dots',None)
            self._apply_lighting(d)
            print('LIVE_WEATHER_REFRESH',self.key,a['time'],f"T={a['temp_c']}C Cloud={a['cloud_pct']}% AOD={a['aod']} DC={d['dc_w']/1000:.2f}kW",flush=True)
        except Exception as exc:
            self.last_live_fetch=time.monotonic()
            print(f'LIVE_WEATHER_WARN {self.key}: refresh failed ({exc})',flush=True)
    def update(self,t):
        if self.use_live and self.live and self.live_hour is None and (time.monotonic()-self.last_live_fetch)>=300.0:
            self._refresh_live()
        frame=int(t*10)*3 if self.live else 0
        if frame==self.frame or self.frame>960:return
        self.frame=frame
        print(frame,file=self.proc.stdin,flush=True)
        d=json.loads(self.proc.stdout.readline());assert d['hash']==self.site.hash
        a=np.asarray(d.pop('dots'),dtype='f').reshape(-1,4)
        self.cloud.CreatePointsAttr().Set(Vt.Vec3fArray.FromNumpy(a[:,:3].copy()))
        self.cloud.CreateWidthsAttr().Set(Vt.FloatArray.FromNumpy(a[:,3].copy()))
        if frame==0:
            self._apply_lighting(d)
        if frame%30==0:print('METERS',self.key,frame,len(a),json.dumps({k:v for k,v in d.items() if k!='rows'}),flush=True)
