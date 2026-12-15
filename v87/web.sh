set -eu
root=$PWD
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
d=$PWD/data/v87/c/$1
mkdir "$d"
mkdir -p "$d"/{studio,data/v8dust,v8/dust,runs}
mkdir "$d/twin";cp twin/clock.mjs "$d/twin/"
cp studio/*.{js,html,json,py} "$d/studio"
ln -s "$PWD/studio/node_modules" "$d/studio/"
cp v8/*.{js,html,py,mjs} "$d/v8/"
cp v8/dust/*.{js,html,py,mjs} "$d/v8/dust/"
ln -s "$PWD/v8/farm" "$d/v8/"
for f in stream-100-5-flat stream-100-5-rolling physical pv contact3;do mkdir -p "$d/data/v8";ln -s "$PWD/data/v8/$f" "$d/data/v8/";done
ln -s "$PWD"/data/v8dust/{kit3,synced,site.json,rocks-100.json} "$d/data/v8dust/"
cd "$d"
guard(){ test ! -e "$root/runs/usage-hold/PAUSED" || exit 75; }
guard
npm --prefix studio test
npm --prefix studio run build
"$root/.local/v8/bin/python" -m v8.studio
node v8/dust/build.mjs
for f in studio/smoke.py v8/view_test.py v8/dust/qa.py;do
 guard
 sed -i "s/as_uri())/as_uri()+'?instances=1')/; /p.on('pageerror'/a\ p.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)" "$f"
 if [[ $f == studio/* ]];then sed -i 's/^ p.on(.*errors.append(m.text).*/    p.on("console",lambda m:errs.append(m.text) if m.type=="error" else None)/' "$f";(cd studio && "$root/.local/viewqa/bin/python" -u smoke.py);else "$root/.local/viewqa/bin/python" -u "$f";fi
done
