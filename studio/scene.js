import {fastView,combine} from './instances.js'
import {height} from './surface.js'
import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { D, SIZE, TILE, HEIGHT } from './engine.js'

import { WHEEL_R, odomStep, wheelSpin } from './odometry.js'

const clouds = `
uniform sampler2D field;
uniform vec2 drift;
uniform vec3 sun;
uniform float cover, density,day;
float amount(vec2 p){
 if(cover>=1.)return 1.;
 float f=texture2D(field,(p-drift)/${TILE}.0+vec2(0.5/${SIZE}.0)).r;
 return smoothstep(0.,0.12,f+cover*1.12-1.12);
}
`
const skyShader =
  clouds +
  `
varying vec3 world;
void main(){
 vec3 d=normalize(world-cameraPosition);
 float h=max(.001,d.y);
 vec2 p=cameraPosition.xz+d.xz*(${HEIGHT}.0-cameraPosition.y)/h;
 float cloud=amount(vec2(p.x,-p.y))*(1.-exp(-density*1.5));
 vec3 clear=mix(vec3(.95,.81,.62),vec3(.08,.38,.77),pow(h,.48));
 float glow=pow(max(0.,dot(d,sun)),200.);
 vec3 col=mix(clear+vec3(1.,.84,.6)*glow*3.,vec3(.89,.91,.94)-.22*cloud,cloud);
 col=mix(vec3(.88,.80,.65),col,smoothstep(.035,.36,h));
 gl_FragColor=vec4(mix(vec3(.014,.025,.064),col,day),1.);
 #include <colorspace_fragment>
}`
function material(hex, roughness = 0.88) {
  return new T.MeshStandardMaterial({ color: hex, roughness })
}
function mesh(parent, geo, mat, x, y, z) {
  const o = new T.Mesh(geo, mat)
  o.position.set(x, y, z)
  parent.add(o)
  return o
}
function box(parent, mat, x, y, z, w, h, d) {
  const o = mesh(parent, new T.BoxGeometry(w, h, d), mat, x, y, z)
  o.castShadow = true
  o.receiveShadow = true
  return o
}
function cells(i) {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 256
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#274977'
  ctx.fillRect(0, 0, 128, 256)
  ctx.fillStyle = '#a8c6db'
  for (let j = 0; j <= 12; j++) {
    ctx.fillRect(0, (j * 256) / 12, 128, 1)
    ctx.fillRect((j * 128) / 6, 0, 1, 256)
  }
  let n = i + 23
  const next = () => {
    n = (Math.imul(n, 1664525) + 1013904223) >>> 0
    return n / 4294967296
  }
  // Alpha stores a fixed deposition propensity, separate from the electrical model.
  const im = ctx.getImageData(0, 0, 128, 256)
  for (let j = 0; j < 32768; j++)
    im.data[j * 4 + 3] = Math.max(0, 255 * (next() - 0.26 * (j / 32768) ** 7))
  const tex = new T.DataTexture(im.data, 128, 256)
  tex.flipY = true
  tex.needsUpdate = true
  tex.colorSpace = T.SRGBColorSpace
  tex.magFilter = T.LinearFilter
  tex.minFilter = T.LinearMipmapLinearFilter
  tex.generateMipmaps = true
  return tex
}
export class View {
  constructor(canvas, select) {
    this.canvas = canvas
    this.select = select
    this.renderer = new T.WebGLRenderer({
      canvas,
      antialias: true,
      powerPreference: 'high-performance',
    })
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 1.65))
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = T.PCFSoftShadowMap
    this.camera = new T.PerspectiveCamera(50, 1, 0.03, 3500)
    this.controls = new OrbitControls(this.camera, canvas)
    this.controls.maxPolarAngle = Math.PI * 0.495
    this.controls.minDistance = 0.4
    this.controls.maxDistance = 350
    this.keys = new Set()
    canvas.addEventListener('keydown', (e) => {
      if ('wasdqe'.includes(e.key.toLowerCase())) {
        e.preventDefault()
        this.keys.add(e.key.toLowerCase())
      }
    })
    canvas.addEventListener('keyup', (e) => this.keys.delete(e.key.toLowerCase()))
    canvas.addEventListener('blur', () => this.keys.clear())
    canvas.addEventListener('pointerdown', (e) => {
      canvas.focus({ preventScroll: true })
      this.down = [e.clientX, e.clientY]
      this.drag = true
    })
    window.addEventListener('pointerup', () => (this.drag = false))
    canvas.addEventListener('pointermove', (e) => {
      if (!this.drag || this.mode !== 'fly') return
      const rot = new T.Euler().setFromQuaternion(this.camera.quaternion, 'YXZ')
      rot.y -= e.movementX * 0.004
      rot.x = T.MathUtils.clamp(rot.x - e.movementY * 0.004, -1.55, 1.55)
      this.camera.quaternion.setFromEuler(rot)
    })
    canvas.addEventListener('click', (e) => {
      if (!this.down || Math.hypot(this.down[0] - e.clientX, this.down[1] - e.clientY) > 4) return
      const r = canvas.getBoundingClientRect(),
        ray = new T.Raycaster()
      ray.setFromCamera(
        {
          x: (2 * (e.clientX - r.left)) / r.width - 1,
          y: 1 - (2 * (e.clientY - r.top)) / r.height,
        },
        this.camera,
      )
      const hit = ray.intersectObjects(this.faces)[0]
      if (hit) this.select(hit.object.userData.index)
    })
    new ResizeObserver(() => this.resize()).observe(canvas)
  }
  resize() {
    const w = this.canvas.clientWidth,
      h = this.canvas.clientHeight
    if (!w || !h) return
    this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    this.camera.updateProjectionMatrix()
  }
  build(sim) {
    if (this.scene) {
      this.scene.traverse((o) => {
        if(o.isInstancedMesh)o.dispose()
        o.geometry?.dispose()
        o.material?.map?.dispose()
        o.material?.normalMap?.dispose()
        o.material?.roughnessMap?.dispose()
        o.material?.dispose()
        o.shadow?.dispose()
      })
      this.u.field.value.dispose()
    }
    this.sim = sim
    const s = (this.scene = new T.Scene()),
      c = sim.c,
      l = sim.layout
    const field = new T.DataTexture(sim.field, SIZE, SIZE, T.RedFormat)
    field.wrapS = field.wrapT = T.RepeatWrapping
    field.magFilter = field.minFilter = T.LinearFilter
    field.needsUpdate = true
    const u = (this.u = {
      field: { value: field },
      drift: { value: new T.Vector2() },
      sun: { value: new T.Vector3() },
      cover: { value: 0 },
      density: { value: 0 },
      day: { value: 1 },surface:{value:new T.Vector4()},
    })
    this.sky = mesh(
      s,
      new T.SphereGeometry(1400, 32, 16),
      new T.ShaderMaterial({
        uniforms: u,
        side: T.BackSide,
        depthWrite: false,
        vertexShader:
          'varying vec3 world; void main(){world=(modelMatrix*vec4(position,1.)).xyz;gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);}',
        fragmentShader: skyShader,
      }),
      0,
      0,
      0,
    )
    this.ambient = new T.HemisphereLight(0xe1efff, 0xecbd8c, 1)
    s.add(this.ambient)
    this.light = new T.DirectionalLight(0xfff0d9, 2)
    s.add(this.light, this.light.target)
    const radius = Math.max(24, Math.hypot(l.span, l.depth) * 0.65)
    this.light.target.position.set(l.span / 2, 0, -l.depth / 2)
    this.light.castShadow = true
    Object.assign(this.light.shadow.camera, {
      left: -radius,
      right: radius,
      top: radius,
      bottom: -radius,
      near: 1,
      far: 850,
    })
    this.light.shadow.mapSize.set(2048, 2048)
    this.light.shadow.normalBias = 0.025
    const ground = material(0xd9b586, 0.97)
    if(this.pbr && window.SolarGround){
      const src=window.SolarGround[c.seed] || window.SolarGround[100]
      const loader=new T.TextureLoader()
      for(const k of ['map','normalMap','roughnessMap']){
        const tex=loader.load(src[k]);tex.wrapS=tex.wrapT=T.MirroredRepeatWrapping
        if(k==='map')tex.colorSpace=T.SRGBColorSpace
        ground[k]=tex
      }
    }
    ground.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, u)
      if(ground.map)shader.vertexShader=shader.vertexShader.replace('#include <uv_vertex>',`#include <uv_vertex>
      vec3 loc=(modelMatrix*vec4(position,1.)).xyz;
      vMapUv=(vec2(loc.x,-loc.z)+vec2(14.,12.))/44.;
      vNormalMapUv=vMapUv;vRoughnessMapUv=vMapUv;`)
      shader.vertexShader =
        'varying vec3 site;\n' +
        shader.vertexShader.replace(
          '#include <begin_vertex>',
          '#include <begin_vertex>\nsite=(modelMatrix*vec4(position,1.)).xyz;',
        )
      shader.fragmentShader =
        clouds +
        'varying vec3 site;\n' +
        shader.fragmentShader.replace(
          '#include <color_fragment>',
          `#include <color_fragment>
    vec2 p=site.xz+sun.xz*${HEIGHT}.0/max(.001,sun.y);
    float shade=amount(vec2(p.x,-p.y));
    float grain=fract(sin(dot(floor(site.xz*50.),vec2(13.1,79.7)))*43758.);
    diffuseColor.rgb*=(.95+.05*grain)*(.36+.64*exp(-density*shade/max(.04,sun.y)));`,
        )
    }
    const density=fastView?2:7
    const geo=l.terrain?new T.PlaneGeometry(l.span+40,l.depth+40,Math.ceil((l.span+40)*density),Math.ceil((l.depth+40)*density)):new T.PlaneGeometry(2300,2300)
    if(l.terrain){
      const v=geo.attributes.position
      for(let i=0;i<v.count;i++)v.setZ(i,height(c,v.getX(i)+l.span/2,v.getY(i)+l.depth/2))
      geo.computeVertexNormals()
    }
    this.ground = mesh(s,geo,ground,l.span/2,0,-l.depth/2)
    if(l.terrain){
      const apron=new T.PlaneGeometry(2300,2300,70,70)
      const v=apron.attributes.position
      for(let i=0;i<v.count;i++)v.setZ(i,.01*(c.grade*v.getX(i)+c.cross*v.getY(i))-.45)
      const horizon=mesh(s,apron,ground,0,0,0)
      horizon.rotation.x=-Math.PI/2
    }
    this.drops=new T.LineSegments(new T.BufferGeometry(),new T.LineBasicMaterial({color:0xcfe6ee,transparent:true,opacity:.5}))
    this.drops.geometry.setAttribute('position',new T.BufferAttribute(new Float32Array(1800*6),3))
    this.drops.frustumCulled=false
    s.add(this.drops)
    s.fog=new T.FogExp2(0xe1cbae,0)
    this.ground.rotation.x = -Math.PI / 2
    this.ground.receiveShadow = true
    this.faces = []
    const metal = material(0xc3c9cb),
      post = material(0x68717b),
      frameGeo = new T.BoxGeometry(c.width, 0.04, c.length),
      postGeo = new T.BoxGeometry(0.072, 1, 0.072),
      faceGeo = new T.PlaneGeometry(c.width - 0.04, c.length - 0.04)
    const shared=fastView?cells(c.seed):null
    this.batch=null
    l.panels.forEach((p, i) => {
      const group = new T.Group()
      s.add(group)
      group.position.set(p.x, p.z, -p.y)
      group.rotation.x = c.tilt * D
      const frame = mesh(group, frameGeo, metal, 0, 0, 0)
      frame.castShadow = frame.receiveShadow = true
      const leg = mesh(s, postGeo, post, p.x, (p.z+(p.base??0)) / 2, -p.y)
      leg.scale.y=p.z-(p.base??0)
      leg.castShadow = leg.receiveShadow = true
      const mat = material(0xffffff, 0.52)
      mat.map = shared || cells(c.seed + i * 191)
      const dust = { value: 0 },mud={value:0}
      mat.onBeforeCompile = (shader) => {
        shader.uniforms.dust = dust;shader.uniforms.surface=u.surface;shader.uniforms.mud=mud
        shader.fragmentShader =
          'uniform float dust,mud; uniform vec4 surface;\n' +
          shader.fragmentShader.replace(
            '#include <map_fragment>',
            `
      vec4 grain=texture2D(map,vMapUv);
      float detail=clamp(1./max(1.,length(fwidth(vMapUv)*vec2(128.,256.))),0.,1.);
      float mask=mix(1.6*dust,step(grain.a,1.6*dust)*step(.000001,dust),detail);
      diffuseColor.rgb*=mix(grain.rgb,vec3(.48,.32,.15),clamp(mask*(.345+.5*dust)*(1.+surface.w*(.8*(.5-vMapUv.y)+surface.y*(vMapUv.x-.5))),0.,1.));
      vec2 uv=vMapUv*vec2(32.,62.);
      float h=fract(sin(dot(floor(uv),vec2(17.3,41.8)))*1158.);
      float bead=1.-smoothstep(.09,.23,length(fract(uv)-vec2(.25+.45*h,.55)));
      float trail=pow(abs(sin(uv.x*1.7+sin(uv.y*.2)*.12)),24.);
      diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.23,.11,.045),min(.8,mud*trail*8.));
      diffuseColor.rgb+=surface.x*(.18*bead*step(.42,h)+.075*trail+.035);`,
          )
      }
      const face = mesh(group, faceGeo, mat, 0, 0.022, 0)
      face.rotation.x = -Math.PI / 2
      face.receiveShadow = true
      face.userData = { index: i, dust,mud }
      this.faces.push(face)
    })
    if(fastView){
      combine(T,s,o=>o.geometry===frameGeo||o.geometry===postGeo)
      const mat=this.faces[0].material,compile=mat.onBeforeCompile
      mat.onBeforeCompile=shader=>{
        compile(shader)
        shader.vertexShader='attribute vec2 deposit; varying vec2 film;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nfilm=deposit;')
        shader.fragmentShader=shader.fragmentShader.replace('uniform float dust,mud;', 'varying vec2 film;').replace('vec4 grain=', 'float dust=film.x,mud=film.y; vec4 grain=')
      }
      const n=this.faces.length,batch=this.batch=new T.InstancedMesh(faceGeo,mat,n)
      faceGeo.setAttribute('deposit',new T.InstancedBufferAttribute(new Float32Array(n*2),2))
      batch.receiveShadow=true
      this.faces.forEach((face,i)=>{
        face.visible=false // selection and outline still use the individual transforms
        face.updateWorldMatrix(true,false)
        batch.setMatrixAt(i,face.matrixWorld)
        batch.setColorAt(i,new T.Color())
      })
      s.add(batch)
    }
    this.outline = new T.BoxHelper(this.faces[0], 0xffb833)
    s.add(this.outline)
    const r = (this.rover = new T.Group())
    s.add(r)
    const dark = material(0x1b2832),
      orange = material(0xee6927)
    box(r, orange, 0, 0.23, 0, 0.7, 0.22, 0.42)
    box(r, dark, 0, 0.43, 0, 0.055, 0.34, 0.055)
    const head = (this.head = new T.Group())
    r.add(head)
    box(head, dark, 0, 0.6, 0, 0.18, 0.11, 0.12)
    mesh(head, new T.CylinderGeometry(0.035, 0.035, 0.04, 16), metal, 0, 0.6, -0.068).rotation.x =
      Math.PI / 2
    box(r, metal, 0, 0.355, 0, 0.44, 0.026, 0.32)
    box(r, dark, 0.35, 0.21, 0, 0.04, 0.08, 0.39)
    this.wheels=[]
    const wheelGeo = new T.CylinderGeometry(WHEEL_R, WHEEL_R, 0.095, 24)
    const spokeGeo = new T.BoxGeometry(0.03, 0.1, 1.7 * WHEEL_R)
    for (let x of [-0.22, 0.22])
      for (let z of [-0.245, 0.245]) {
        const wheel = mesh(r, wheelGeo, dark, x, WHEEL_R, z)
        wheel.rotation.x = Math.PI / 2
        mesh(wheel, spokeGeo, metal, 0, 0, 0) // light bar across the hub makes the spin visible
        wheel.userData.side = -z // group +z is the rover's right side
        this.wheels.push(wheel)
        wheel.castShadow = true
      }
    // Odometry ghost (translucent body) and its dead-reckoned trail, drifting from the true pose.
    this.ghost = new T.Group()
    box(this.ghost, new T.MeshBasicMaterial({ color: 0xd9304f, transparent: true, opacity: 0.35, depthWrite: false }), 0, 0.23, 0, 0.7, 0.22, 0.42)
    s.add(this.ghost)
    this.trailPts = new Float32Array(3 * 4096)
    this.trail = new T.Line(new T.BufferGeometry(), new T.LineBasicMaterial({ color: 0xd9304f }))
    this.trail.geometry.setAttribute('position', new T.BufferAttribute(this.trailPts, 3))
    this.trail.frustumCulled = false
    s.add(this.trail)
    this.odom = null
    const points = l.path?l.path.map(p=>new T.Vector3(p.x,p.z+.04,-p.y)):l.route.map(([x, y]) => new T.Vector3(x, 0.04, -y))
    const line = new T.Line(
      new T.BufferGeometry().setFromPoints(points),
      new T.LineDashedMaterial({ color: 0x21605a, dashSize: 0.42, gapSize: 0.26 }),
    )
    line.computeLineDistances()
    s.add(line)
    this.resize()
    this.setMode('orbit')
    this.update(0)
  }
  setMode(mode) {
    this.mode = mode
    this.controls.enabled = mode === 'orbit'
    const { span, depth } = this.sim.layout
    if (mode === 'orbit') {
      const size = Math.max(span, depth, 6) * Math.max(0.86, 1.08 / this.camera.aspect)
      this.controls.target.set(span / 2, 0.5, -depth / 2)
      this.camera.position.set(span / 2 + size * 0.64, size * 0.73, -depth / 2 + size * 0.96)
      this.controls.update()
    }
    if (mode === 'fly') this.canvas.focus({ preventScroll: true })
  }
  update(selected) {
    const sim = this.sim,
      s = sim.current,
      u = this.u,
      c = sim.c
    const day = T.MathUtils.clamp((s.sun.up + 0.06) * 5, 0, 1)
    u.drift.value.set(sim.dx % TILE, sim.dy % TILE)
    u.cover.value = c.cover / 100
    u.density.value = c.tau
    u.day.value = day
    u.sun.value.set(s.sun.east, s.sun.up, -s.sun.north)
    this.light.position.copy(this.light.target.position).addScaledVector(u.sun.value, 400)
    this.light.intensity = s.sun.dni / 330
    this.ambient.intensity = 0.11 + day * (0.7 + s.sun.dhi / 200)
    const wet=s.surface?.wet??0,air=s.surface?.airborne??0
    u.surface.value.set(wet,Math.sin(c.bearing*D),sim.t,c.coupled)
    this.scene.fog.density=c.coupled?.002*c.turbidity+.052*air:0
    this.ground.material.roughness=.97-.63*wet
    const count=c.coupled?Math.floor(Math.min(1800,c.rain*38+air*900)):0
    const v=this.drops.geometry.attributes.position
    this.drops.geometry.setDrawRange(0,2*count)
    this.drops.material.color.set(c.rain?'#cfe6ee':'#cd9a52')
    for(let i=0;i<count;i++){
      const x=((i*73.67+sim.dx)%36+36)%36-18+s.rover.x
      const y=((i*37.31+sim.dy)%36+36)%36-18+s.rover.y
      const z=height(c,x,y)+((i*31.179-sim.t*(c.rain?6:.13))%7+7)%7
      v.setXYZ(2*i,x,z,-y)
      v.setXYZ(2*i+1,x+.018*c.wind*Math.sin(c.bearing*D),z-(c.rain?.18:.008),-y-.018*c.wind*Math.cos(c.bearing*D))
    }
    if(count)v.needsUpdate=true
    this.ground.material.color
      .set(this.ground.material.map?'#ffffff':c.soil > 1 ? '#bb9066' : c.soil < 1 ? '#a6a39b' : '#d9b586')
      .multiplyScalar(1 - 0.004 * c.moisture-.3*wet)
    if(this.batch){
      const film=this.batch.geometry.attributes.deposit,color=this.batch.instanceColor
      this.batch.material.roughness=.52-.39*wet
      let changed=false
      s.panels.forEach((p,i)=>{
        const t=Math.fround(.32+.68*p.trans),d=Math.fround(1-p.sr),m=Math.fround(s.surface?.mud[p.row]??0)
        if(film.getX(i)!==d||film.getY(i)!==m||color.getX(i)!==t){
          film.setXY(i,d,m);color.setXYZ(i,t,t,t);changed=true
        }
      })
      if(changed){film.needsUpdate=true;color.needsUpdate=true}
    }else this.faces.forEach((o, i) => {
      const p = s.panels[i]
      o.material.color.setScalar(0.32 + 0.68 * p.trans)
      o.material.roughness=.52-.39*wet
      o.userData.mud.value=s.surface?.mud[p.row]??0
      o.userData.dust.value = 1 - p.sr
    })
    this.outline.setFromObject(this.faces[selected])
    this.rover.position.set(s.rover.x, s.rover.z??0, -s.rover.y)
    this.rover.rotation.set(-(s.rover.roll??0),s.rover.yaw,s.rover.pitch??0,'YZX')
    s.rover.wheels?.forEach(([x,y,z],i)=>this.wheels[i].position.copy(this.rover.worldToLocal(new T.Vector3(x,z+WHEEL_R,-y))))
    this.head.rotation.y = -s.rover.yaw
    this.roll(s.rover, sim.t)
  }
  /** Spin wheels by distance / radius and advance the odometry ghost from the true pose increment. */
  roll(rv, t) {
    const p = this.prevPose
    this.prevPose = { x: rv.x, y: rv.y, yaw: rv.yaw, t }
    if (!p || t < p.t || Math.hypot(rv.x - p.x, rv.y - p.y) > 25) { // first frame, restart or jump: re-anchor
      this.odom = { x: rv.x, y: rv.y, yaw: rv.yaw }
      this.trailN = 0
    } else {
      const dyaw = Math.atan2(Math.sin(rv.yaw - p.yaw), Math.cos(rv.yaw - p.yaw))
      const ds = (rv.x - p.x) * Math.cos(p.yaw + dyaw / 2) + (rv.y - p.y) * Math.sin(p.yaw + dyaw / 2)
      for (const w of this.wheels) w.rotation.y -= wheelSpin(ds, dyaw, w.userData.side)
      if (ds || dyaw) this.odom = odomStep(this.odom, ds, dyaw, t - p.t)
    }
    const o = this.odom
    this.ghost.position.set(o.x, (rv.z ?? 0) + 0.01, -o.y)
    this.ghost.rotation.set(0, o.yaw, 0)
    if (this.trailN < 4096 && (this.trailN === 0 || Math.hypot(o.x - this.trailPts[3 * this.trailN - 3], -o.y - this.trailPts[3 * this.trailN - 1]) > 0.1)) {
      this.trailPts.set([o.x, (rv.z ?? 0) + 0.06, -o.y], 3 * this.trailN++)
      this.trail.geometry.attributes.position.needsUpdate = true
    }
    this.trail.geometry.setDrawRange(0, this.trailN)
  }
  draw(dt) {
    const cam = this.camera,
      r = this.rover.position,
      k = this.keys
    if (this.mode === 'fly') {
      const axis = (a, b) => Number(k.has(a)) - Number(k.has(b))
      cam.translateZ(axis('s', 'w') * dt * 8)
      cam.translateX(axis('d', 'a') * dt * 8)
      cam.position.y += axis('e', 'q') * dt * 6
      cam.position.y = Math.max(.14+height(this.sim.c,cam.position.x,-cam.position.z), cam.position.y)
    } else if (this.mode === 'rover') {
      cam.position.set(r.x, r.y+.6, r.z)
      cam.lookAt(r.x, r.y+.6 + Math.tan(20 * D), r.z - 1)
    } else if (this.mode === 'follow') {
      cam.position.set(r.x + 3.1, r.y+2.35, r.z + 2.3)
      cam.lookAt(r.x, r.y+.85, r.z - 0.85)
    } else this.controls.update()
    this.sky.position.copy(cam.position)
    this.renderer.render(this.scene, cam)
  }
}
