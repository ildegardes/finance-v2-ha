#!/bin/sh
# Read-only diagnostics of the installed regular Supervisor add-on.
set -eu
unset DOCKER_CONTEXT
export DOCKER_HOST=unix:///var/run/docker.sock
if [ "$#" -lt 1 ]; then
    printf '%s\n' 'Uso: sh finance_v17_diagnostico_regular.sh addon_<repositorio>_finance_v17 [1..50 amostras]' >&2
    exit 2
fi
container=$1
samples=${2:-10}
case "$container" in
    addon_*_finance_v17) ;;
    *) echo 'Selecione o contêiner do slug regular finance_v17.' >&2; exit 2 ;;
esac
if [ "$(docker inspect --format '{{.State.Running}}' "$container")" != true ]; then
    echo 'O app regular precisa estar em execução.' >&2
    exit 1
fi
docker inspect --format 'image={{.Image}} restart={{.RestartCount}} oom={{.State.OOMKilled}}' "$container"
docker stats --no-stream --format 'CPU={{.CPUPerc}} RAM={{.MemUsage}} RX/TX={{.NetIO}} PIDs={{.PIDs}}' "$container"
docker exec -i "$container" python - "$samples" <<'PY'
from collections import Counter
from contextlib import closing
from datetime import date, timedelta
import json
from math import ceil
from pathlib import Path
import sqlite3
from statistics import median
import sys
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from finance_v2 import __version__
from finance_v2.api import Application
from finance_v2.mcp_management import CONTRACT, TOOLS

samples = int(sys.argv[1])
if not 1<=samples<=50:
    raise SystemExit('Use entre 1 e 50 amostras.')
token = json.loads(Path('/data/options.json').read_text(encoding='utf-8'))['ui_token']
base = 'http://127.0.0.1:8766'
health = '/api/v2/health'

def get(path):
    request = Request(base+path,headers={'Authorization':'Bearer '+token})
    with urlopen(request,timeout=45) as response:
        return json.load(response)

def timed(path):
    errors = Counter()
    times = []
    for _ in range(samples):
        start = perf_counter()
        try:
            get(path)
        except HTTPError as error:
            errors[f'HTTP_{error.code}'] += 1
        except OSError:
            errors['TRANSPORT'] += 1
        else:
            times.append((perf_counter()-start)*1000)
    times.sort()
    return {'samples':samples,'ok':len(times),'errors':dict(errors),
            'p50_ms':round(median(times),1) if times else None,
            'p95_ms':round(times[ceil(.95*len(times))-1],1) if times else None,
            'max_ms':round(times[-1],1) if times else None}

def inventory():
    paths = ('finance_projection_link_events','of_classification_events','of_transactions','expenses')
    with closing(sqlite3.connect('file:/data/finance_v2.sqlite3?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        return {
            'integrity_ok':db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],
            'quick_check_ok':db.execute('PRAGMA quick_check').fetchall()==[('ok',)],
            'foreign_keys_ok':db.execute('PRAGMA foreign_key_check').fetchone() is None,
            'journal_mode':db.execute('PRAGMA journal_mode').fetchone()[0],
            'table_counts':{name:db.execute(f'SELECT count(*) FROM {name}').fetchone()[0] for name in paths},
            'sync_runs':dict(db.execute('SELECT state,count(*) FROM of_sync_runs GROUP BY state')),
            'bank_leases':db.execute('SELECT count(*) FROM of_connections WHERE lease_token IS NOT NULL').fetchone()[0],
            'snaptrade_lease':bool(db.execute('SELECT lease_token IS NOT NULL FROM st_state').fetchone()[0]),
        }

def services():
    counts = Counter()
    for proc in Path('/proc').glob('[0-9]*/cmdline'):
        try:
            argv = proc.read_bytes().rstrip(b'\0').split(b'\0')
        except OSError:
            continue
        if argv[-3:-1]==[b'-m',b'finance_v2'] and argv[-1] in (b'serve',b'scheduler'):
            counts[argv[-1].decode()] += 1
    return dict(counts)

server = get(health)
before = inventory()
timings = {'health':timed(health)}
today = date.today()
for days in (30,365,1095):
    query = urlencode({'start':(today-timedelta(days=days-1)).isoformat(),'end':today.isoformat(),'view':'cards'})
    timings[f'cards_{days}_days'] = timed('/api/v2/open-finance/adjusted?'+query)
after = inventory()
print(json.dumps({'version':__version__,'health':server,'mcp_contract':CONTRACT,
                  'mcp_catalog_size':len(Application.mcp_tools(None))+len(TOOLS),'before':before,'after':after,
                  'processes':services(),'latency':timings},indent=2))
PY
logs=$(docker logs --since 1h --tail 1000 "$container" 2>&1)
printf '%s\n' "$logs" | grep -E 'scheduler_tick (\{|dur)|scheduler_tick_duration_seconds=' || :
printf '%s\n' "$logs" | grep -Eio 'STORAGE_BUSY|SQLITE_BUSY|SERVER_BUSY|SYNC_BUSY|SNAPTRADE_BUSY|database is locked|IO_DETACHED' | sort | uniq -c || :
