"""Run independent ARM verification programs, preserving their individual logs."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import subprocess,sys,time,json,argparse
HERE=Path(__file__).resolve().parent
JOBS=[('continuous','test_continuous.py'),('navigation','test_navigation.py'),('catalog','test_catalog.py'),('catalog-stress','test_catalog_stress.py'),('mono','test_mono.py'),('render','test_render.py'),('picker','test_picker.py'),('font','test_fonts.py'),
      ('reading','test_reading.py'),('backend','test_backend.py'),('paratype','test_paratype.py'),
      ('battery','test_battery.py'),('poweroff','test_poweroff.py'),('poweroff-menu','test_poweroff_menu.py'),
      ('persistence','test_persistence.py'),('redraw','test_redraw.py'),('r10','test_r10.py'),
      ('r10-1','test_r10_1.py'),('regression','regression.py'),
      ('sleep','test_sleep_policy.py'),('retry','test_retry.py'),
      ('search-power',[str(HERE/'test_search_power.py'),'--report',str(HERE/'search-power-verification.json')]),
      ('wake-keys','test_wake_keys.py'),('telemetry','test_telemetry.py'),('adaptive','test_adaptive.py'),('isolation','test_isolation.py'),
      ('version',[str(HERE/'test_version.py'),'--report',str(HERE/'version-verification.json')])]
def run(job):
    name,script=job;args=script if isinstance(script,list) else [str(HERE/script)];start=time.monotonic()
    with (HERE/(name+'-tests.log')).open('w',encoding='utf-8') as log:
        p=subprocess.run([sys.executable,'-B','-X','utf8',*args],stdout=log,stderr=subprocess.STDOUT)
    result={'name':name,'exit_code':p.returncode,'seconds':round(time.monotonic()-start,2)}
    print(json.dumps(result),flush=True);return result
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--only',nargs='+',choices=[j[0] for j in JOBS]);args=ap.parse_args()
    jobs=[j for j in JOBS if not args.only or j[0] in args.only]
    with ThreadPoolExecutor(max_workers=5) as pool:results=list(pool.map(run,jobs))
    if args.only and (HERE/'suite-results.json').exists():
        prior={x['name']:x for x in json.loads((HERE/'suite-results.json').read_text())}
        prior.update({x['name']:x for x in results});results=[prior[j[0]] for j in JOBS if j[0] in prior]
    (HERE/'suite-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    raise SystemExit(1 if any(x['exit_code'] for x in results) else 0)
