// Read-only Studio entry point, compiled separately from the frozen offline app.
playingState(false)
document.querySelector('header nav').remove()
document.querySelector('aside').style.display='none';document.querySelector('aside').insertAdjacentHTML('beforebegin', '<aside>'+'<div class="box"><h2>Live sensors</h2><p id="linkstate"></p>'+['rgb','depth','thermal'].map(k=>'<h3>'+k+'</h3><img width="100%" id="latest-'+k+'">').join('')+'</div></aside>')
for(const k of ['run','step','restart','speed'])$(k).hidden=true
let previous=-1
async function poll(){
 try{
  const packet=await (await fetch('/latest.json',{cache:'no-store'})).json()
  if(packet.frame!==previous){
   if(previous<0||previous>packet.frame){
    sim=new Simulation(packet.clock.c);view?.build(sim);history=[];selected=1
    $('panel').replaceChildren(...sim.layout.panels.map((p,i)=>new Option(p.id,i)))
    set('site','SolarLab twin · '+sim.c.rows+' × '+sim.c.columns)
    set('layout','Seed '+sim.c.seed+' · local ROS 2 monitor')
   }
   Object.assign(sim,packet.clock);sim.current=packet.state;record()
   for(const [k,src] of Object.entries(packet.images))$('latest-'+k).src='data:image/png;base64,'+src
   previous=packet.frame;refresh()
  }
  set('linkstate',(packet.streams?.rgb.source??'analytic')+' RGB · analytic lidar & IR · Frame '+previous+' · last received '+new Date().toLocaleTimeString())
 }catch(e){set('linkstate','Waiting for twin · '+e.message)}
 setTimeout(poll,500)
}
poll()
