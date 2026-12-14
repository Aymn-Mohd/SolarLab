// Optics stay in the solver. This RGB proxy receives only the local transmission.
import {W,H} from './engine.mjs'
const rimRGB=[143,150,157],lineRGB=[98,122,140],glassRGB=[24,55,88],dustRGB=[201,166,116]
export function paint(tr,index=0,w=256,h=512){
 const a=new Uint8Array(4*w*h)
 let seed=(5788+index*741)>>>0
 const axis=Array.from({length:w},(_,x)=>{
  const u=(x+.5)/w
  return {u,X:u*W-.5}
 })
 for(let y=0;y<h;y++){
  const v=1-(y+.5)/h,Y=v*H-.5
  for(let x=0;x<w;x++){
  const {u,X}=axis[x],k=4*(y*w+x)
  let tau=0
  if(tr)for(let i=Math.floor(X);i<=Math.floor(X)+1;i++)for(let j=Math.floor(Y);j<=Math.floor(Y)+1;j++)
    tau+=(1-Math.abs(i-X))*(1-Math.abs(j-Y))*(1-tr[Math.min(H-1,Math.max(0,j))*W+Math.min(W-1,Math.max(0,i))])
  seed=(Math.imul(1664525,seed)+1013904223)>>>0
  const noise=seed/4294967296
  const cover=Math.min(.85,tau*2.4*(.46+.9*noise)+(noise<tau*.65?.29:0))
  const rim=Math.min(u,1-u,v*2,(1-v)*2)<.012
  const line=Math.min(u*6%1,v*12%1)<.025
  const base=rim?rimRGB:line?lineRGB:glassRGB
  for(let j=0;j<3;j++)a[k+j]=Math.round(base[j]*(1-cover)+dustRGB[j]*cover)
  a[k+3]=255
 }
 }
 return a
}
