const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync('runs/v1/replay.html','utf8');
const env={};
for(const id of ['cam','pick','seek','clock','stats','play','night','compare','route','dot'])env[id]={selectedIndex:0,value:0,setAttribute(k,v){this[k]=v}};
vm.createContext(env);
vm.runInContext(html.split('<script>')[1].split('</script>')[0],env);
for(let k=0;k<4;k++){
  env.pick.selectedIndex=k;
  env.pick.onchange();
  for(let i=0;i<=env.seek.max;i++){
    env.seek.value=i;
    vm.runInContext('update()',env);
    assert(env.cam.src.startsWith('data:image/jpeg;base64,'));
    assert(!/NaN|undefined/.test(env.stats.innerHTML+env.clock.textContent));
  }
}
console.log('Replay logic OK: 4 tracks, all frames');
