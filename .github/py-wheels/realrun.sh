# usage: realrun.sh <pkg> <py> <mode free|pin> <glibc minor>
# Runs the real pip (and uv) of a venv for that Python, wheels only, for Linux x86_64 glibc 2.<g>.
p=$1; py=$2; m=$3; g=$4; o=real/$p@$py@$m@$g
[ -s $o.json ] && exit 0
if [ $m = pin ]; then v=$(python3 -I -c "import json;print(json.load(open('json/$p.json'))['info']['version'])" 2>/dev/null || cat res2/$p@3.12@pin@35.in | cut -d= -f3); req="$p==$v"; else req="$p"; fi
plats=""; for i in $(seq 5 $g); do plats="$plats --platform manylinux_2_${i}_x86_64"; done
plats="$plats --platform manylinux1_x86_64 --platform manylinux2010_x86_64 --platform manylinux2014_x86_64"
t=$(mktemp -d)
timeout 500 venv/$py/bin/python -m pip install --dry-run --ignore-installed --only-binary=:all: $plats --target $t/x --report $t/r.json -q --disable-pip-version-check "$req" > $o.pip.log 2>&1
prc=$?
timeout 300 python3 -m uv pip install --dry-run --python venv/$py --python-platform x86_64-manylinux_2_$g --only-binary :all: --color never "$req" > $o.uv.log 2>&1
urc=$?
python3 -I -c "
import json,re
d={}
try:
    r=json.load(open('$t/r.json')); d={re.sub(r'[-_.]+','-',i['metadata']['name']).lower():i['metadata']['version'] for i in r['install']}
except Exception: pass
u={}
for l in open('$o.uv.log'):
    mm=re.match(r'\s*\+ (\S+)==(\S+)',l)
    if mm: u[re.sub(r'[-_.]+','-',mm.group(1)).lower()]=mm.group(2)
json.dump({'req':'$req','pip_rc':$prc,'pip':d,'uv_rc':$urc,'uv':u},open('$o.json','w'))"
rm -rf $t
