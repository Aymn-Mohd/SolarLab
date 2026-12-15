set -eo pipefail
guard(){ test ! -e runs/usage-hold/PAUSED || exit 75; }
guard
root=$PWD
d=$root/releases/$1
mkdir "$d"
mkdir "$d"/{viewers,evidence}
for k in mask npz ros2 export2 c4-stock c4-png atlas2 replay2 tile1 vpr2 orb-test2 phys1 lane2 web2 web-draw d-ray d-ir d-stage1 d-sensor d-kiss d-orb d-turn1 d-turn2 clean2 report;do
 test "$(cat runs/v3/v87-$k.exit)" = 0
 cp "runs/v3/v87-$k.log" "$d/evidence/$k.log"
done
cp releases/v0.8.7-review/* "$d/"
cp releases/v0.8.7-AB/{before,after,sam}.json "$d/evidence/"
cp data/v87/c/clean2/{SOURCE_COMMIT,source.tar.gz} "$d/"
cp v87/GUIDE.md "$d/"
cat v87/CHANGES.md v87/energyfarm/CHANGES.md >"$d/CHANGES.md"
git log --oneline 409699d..HEAD >"$d/commits.txt"
cp data/v8dust/v87-c4-png/replay.mp4 "$d/Isaac-Dust.mp4"
for v in c4-stock c4-png atlas2;do cp data/v8dust/v87-$v/checks.json "$d/evidence/$v.json";done
cp data/v87/c/v87-tile1/test/{floor,comparison}.json data/v87/c/v87-phys1/contact.json "$d/evidence/"
cp data/v8/v87-lane2/summary.json "$d/evidence/lanes.json"
cp data/v8/v87-phys1/summary.json "$d/evidence/rejected-thin-lanes.json"
cp data/v87/c/web2/runs/studio/{home,rover,follow}.png "$d/evidence/"
cp data/v87/c/web2/data/v8dust/studio.png "$d/evidence/dust.png"
cp data/v87/c/web2/data/v8/view.png "$d/evidence/replay.png"
guard
tar czf "$d/evidence/pilots.tar.gz" data/v87/c/{vpr1,vpr2}/*/*.json data/v87/c/{orb2,d-orb}/*/scores.json data/v87/c/d-kiss/*/result.json runs/v85/v87-{c4-png,c4-stock,atlas2,tile1-*,phys1-*,lane2-contact}.csv
copy_views(){
 cp "$1/studio/dist/SolarLab-Studio.html" "$d/viewers/SolarLab-Studio-$2.html"
 cp "$1/releases/v0.8-dev/SolarLab-Results.html" "$d/viewers/SolarLab-Replay-$2.html"
 cp "$1/releases/v0.8-dust-dev/SolarLab-Dust-Studio.html" "$d/viewers/SolarLab-Dust-$2.html"
}
copy_views data/v87/c/web2 stock
stage=$(mktemp -d "$root/data/v87/c/pack.XXXXXX")
echo "$stage"
mkdir -p "$stage"/{studio,v8/dust}
cp studio/*.{js,html,json} "$stage/studio/"
cp v8/*.{js,html,py,mjs} "$stage/v8/"
cp v8/dust/*.{js,html,py,mjs} "$stage/v8/dust/"
ln -s "$root/studio/node_modules" "$stage/studio/"
ln -s "$root/v8/farm" "$stage/v8/"
ln -s "$root/data/v87/c/web2/data" "$stage/data"
sed -i 's/^export const fastView = .*/export const fastView = true/' "$stage/studio/instances.js"
(cd "$stage";npm --prefix studio run build;"$root/.local/v8/bin/python" -m v8.studio;node v8/dust/build.mjs)
copy_views "$stage" fast
guard
export PLAYWRIGHT_BROWSERS_PATH=$root/.local/browsers
.local/viewqa/bin/python - "$d" <<'PY'
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
 for path in sorted((Path(sys.argv[1])/'viewers').glob('*.html')):
  errors=[];p=b.new_page();p.context.set_offline(True)
  p.on('pageerror',lambda e:errors.append(str(e)))
  p.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
  p.add_init_script("""window.n=0;let g=WebGL2RenderingContext.prototype;let f=g.drawElementsInstanced;g.drawElementsInstanced=function(...args){n++;return f.apply(this,args)}""")
  p.goto(path.as_uri());p.wait_for_selector('canvas')
  if 'fast' in path.name:p.wait_for_function('n>0',timeout=10000)
  p.wait_for_timeout(450)
  print(path.name,p.evaluate('n'),errors,flush=True)
  assert not errors
  p.close()
 b.close()
PY
guard
(cd "$d";find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum > SHA256SUMS;sha256sum -c --quiet SHA256SUMS;wc -l SHA256SUMS)
du -sh "$d"
