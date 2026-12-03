"""Run the exact released images against owned, synthetic Docker volumes only."""
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parent
OUTPUT = Path(sys.argv[1]).resolve()
OUTPUT.mkdir(parents=True,exist_ok=False)
ORIGIN = 'finance-v17:0.1.43-open-finance.1-arm64'
CANDIDATE = 'finance-v17:0.1.45-open-finance.1-arm64'
TOKEN = 'finance-v17-promotion-'+uuid.uuid4().hex[:12]
LABEL = 'finance.synthetic='+TOKEN


def docker(*args,required=True,timeout=60):
    result = subprocess.run(['docker',*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
    if result.returncode and required:
        raise RuntimeError(f'{args[0]} failed: {result.stderr[-2400:]}')
    return result


def inspect(kind,name):
    return json.loads(docker(kind,'inspect',name).stdout)[0]


def evidence(path,content):
    (OUTPUT/path).write_text(content.rstrip()+'\n',encoding='utf-8')


def json_result(result):
    return json.loads(result.stdout)


volume_ids=[]
containers=[]
row={'architectures':{'upgrade':'linux/arm64 emulated'},'network':'none','ports_published':False}
mount=f'type=bind,src={ROOT/"promotion_fixture.py"},target=/fixture.py,readonly'


def volume(suffix):
    name=TOKEN+'-'+suffix
    docker('volume','create','--label',LABEL,name)
    volume_ids.append(name)
    return name


def container_options(data):
    return ['--platform','linux/arm64','--network','none','--read-only',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--memory','768m','--cpus','2',
            '--tmpfs','/tmp:rw,nosuid,size=64m','--label',LABEL,'--mount',mount,
            '--mount',f'type=volume,src={data},target=/data']


def helper(image,data,mode,backup=None):
    flags=container_options(data)
    if backup:
        flags+=['--mount',f'type=volume,src={backup},target=/backup']
    return docker('run','--rm',*flags,'--entrypoint','python',image,'/fixture.py',mode,timeout=90)


def service(image,data,suffix,cycles=1):
    name=TOKEN+'-'+suffix
    docker('create','--name',name,*container_options(data),image)
    containers.append(name)
    placement=inspect('container',name)
    assert placement['HostConfig']['NetworkMode']=='none' and not placement['HostConfig']['PortBindings']
    snapshots=[]
    probes=[]
    for cycle in range(cycles):
        docker('start',name)
        deadline=time.monotonic()+150
        while time.monotonic()<deadline:
            if docker('exec',name,'python','/fixture.py','ping',required=False,timeout=12).returncode==0:
                break
            if not inspect('container',name)['State']['Running']:
                raise RuntimeError(f'App exited before readiness: {suffix}')
            time.sleep(1)
        else:
            raise RuntimeError(f'App readiness not confirmed: {suffix}')
        snapshots.append(json_result(docker('exec',name,'python','/fixture.py','inventory')))
        probes.append(json_result(docker('exec',name,'python','/fixture.py','probe')))
        docker('stop','--time','20',name,timeout=30)
        stop=inspect('container',name)['State']
        assert stop['ExitCode']==0 and stop['Pid']==0 and not stop['OOMKilled'], suffix
    logs=docker('logs',name)
    assert 'forced KILL' not in logs.stderr and 'lifecycle: stopped status=0' in logs.stderr
    evidence(suffix+'-startup.log',logs.stdout+logs.stderr)
    return snapshots,probes


try:
    data=volume('active')
    backup=volume('backup')
    rollback=volume('restore')
    helper(ORIGIN,data,'seed')
    old,old_probe=service(ORIGIN,data,'baseline')
    assert old[0]['schema']==16 and old[0]['migrations']==list(range(1,17))
    helper(ORIGIN,data,'backup',backup)
    new,new_probe=service(CANDIDATE,data,'upgrade',cycles=2)
    assert new[0]==new[1] and new_probe[0]==new_probe[1]
    assert new[0]['schema']==18 and new[0]['migrations']==list(range(1,19))
    for key in ('inventory','integrity','fk_violations','options_sha256','registry_sha256','keyring_sha256','credential_decryption'):
        assert old[0][key]==new[0][key], key
    for key in ('dashboard_summary','tools_sha256','http','mcp_summary'):
        assert old_probe[0][key]==new_probe[0][key], key
    helper(CANDIDATE,data,'idempotence')
    helper(ORIGIN,data,'guard')
    helper(ORIGIN,rollback,'restore',backup)
    restored,restored_probe=service(ORIGIN,rollback,'rollback')
    assert restored==old and restored_probe==old_probe
    row.update(status='PASS',baseline=old[0],upgrade=new[0],rollback=restored[0],http_and_mcp=new_probe,
               restart='PASS',applied=[17,18],reapply=[],rollback_schema_guard='PASS')
except BaseException as error:
    row.update(status='FAIL',error=str(error))
    for name in containers:
        if docker('inspect',name,required=False).returncode==0:
            logs=docker('logs',name,required=False)
            evidence(name.removeprefix(TOKEN+'-')+'-failure.log',logs.stdout+'\n'+logs.stderr)
    raise
finally:
    evidence('upgrade-results.json',json.dumps(row,indent=2,ensure_ascii=False))
    for name in containers:
        if inspect('container',name)['Config']['Labels']['finance.synthetic']!=TOKEN:
            raise RuntimeError('Unexpected container label')
        if inspect('container',name)['State']['Running']:
            docker('stop','--time','20',name,timeout=30)
        docker('rm',name)
    for name in volume_ids:
        if inspect('volume',name)['Labels']['finance.synthetic']!=TOKEN:
            raise RuntimeError('Unexpected volume label')
        docker('volume','rm',name)
if row['status']=='PASS':
    print(json.dumps({'status':'PASS','schemas':[16,18,16],'tables_preserved':len(row['upgrade']['inventory']),
                      'restart':'PASS','rollback':'PASS','mcp':'PASS'},sort_keys=True))
