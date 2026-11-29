# usage: defrun.sh <pkg> <py>   default pip (sdists allowed), this machine (glibc 2.39), dry run
p=$1; py=$2; o=deflt/$p@$py
[ -s $o.json ] && exit 0
t=$(mktemp -d)
timeout 300 venv/$py/bin/python -m pip install --dry-run --ignore-installed --report $t/r.json -q --disable-pip-version-check "$p" > $o.log 2>&1
rc=$?
python3 -I -c "
import json,re
d={};s=[]
try:
    r=json.load(open('$t/r.json'))
    for i in r['install']:
        n=re.sub(r'[-_.]+','-',i['metadata']['name']).lower(); d[n]=i['metadata']['version']
        u=i.get('download_info',{}).get('url','')
        if not u.endswith('.whl'): s.append(n)
except Exception: pass
json.dump({'rc':$rc,'pins':d,'sdists':s},open('$o.json','w'))"
rm -rf $t
