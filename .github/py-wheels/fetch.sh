p=$1; f=json/$p.json; [ -s $f ] && exit 0
curl -sf --max-time 120 -o $f.tmp https://pypi.org/pypi/$p/json && mv $f.tmp $f || echo "FAIL $p" >> fetch_err.txt
