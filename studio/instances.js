// Static meshes only. Keep interactive glass separate when individual maps change.
export const fastView = new URLSearchParams(location.search).get('instances') === '1'
export function combine(T,root,filter) {
  const groups=new Map()
  root.updateMatrixWorld(true)
  const inverse=root.matrixWorld.clone().invert()
  root.traverse(o=>{
    if(!o.isMesh||o.isInstancedMesh||!filter(o))return
    const key=o.geometry.uuid+o.material.uuid
    if(!groups.has(key))groups.set(key,[])
    groups.get(key).push(o)
  })
  for(const objects of groups.values()){
    if(objects.length<2)continue
    const first=objects[0],mesh=new T.InstancedMesh(first.geometry,first.material,objects.length)
    mesh.castShadow=first.castShadow;mesh.receiveShadow=first.receiveShadow
    objects.forEach((obj,i)=>{
      mesh.setMatrixAt(i,new T.Matrix4().multiplyMatrices(inverse,obj.matrixWorld))
      obj.removeFromParent()
    })
    root.add(mesh)
  }
}
