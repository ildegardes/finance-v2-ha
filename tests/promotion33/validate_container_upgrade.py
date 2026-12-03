"""Qualify the two release images using disposable ARM64 volumes and no network."""
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parent
OUTPUT = Path(sys.argv[1]).resolve()
OUTPUT.mkdir(parents=True,exist_ok=False)
ORIGIN = 'finance-v17:0.1.45-open-finance.1-arm64'
CANDIDATE = 'finance-v17:0.1.46-open-finance.1-arm64'
TOKEN = 'finance-v17-promotion33-'+uuid.uuid4().hex[:12]
LABEL = 'finance.synthetic='+TOKEN
volume_ids = []
containers = []


def docker(*args,required=True,timeout=65):
    result = subprocess.run(['docker',*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
    if result.returncode and required:
        raise RuntimeError(f'{args[0]} failed: {(result.stdout+result.stderr)[-2200:]}')
    return result


def inspect(kind,name):
    return json.loads(docker(kind,'inspect',name).stdout)[0]


def assemble_fixture():
    base = (ROOT.parent/'promotion32'/'promotion_fixture.py').read_text(encoding='utf-8')
    base, sep, _ = base.partition("\nmode = sys.argv[1]")
    assert sep
    base = base.replace("assert __version__=='0.1.43-open-finance.1'",
                        "assert __version__=='0.1.45-open-finance.1'",1)
    base = base.replace('migrations.migrate(DB)==list(range(1,17))','migrations.migrate(DB)==list(range(1,19))',1)
    base = base.replace("        if ver==18:\n            assert db.execute('SELECT count(*) FROM of_classification_manual_batches').fetchone()[0]==0\n"
                        "            assert db.execute('SELECT count(*) FROM finance_projection_link_events').fetchone()[0]==0\n",'')
    target = OUTPUT / 'fixture-runtime.py'
    target.write_text(base+'\n'+(ROOT/'upgrade_fixture.py').read_text(encoding='utf-8'),encoding='utf-8')
    return f'type=bind,src={target},target=/fixture.py,readonly'


def volume(suffix):
    name=TOKEN+'-'+suffix
    docker('volume','create','--label',LABEL,name)
    volume_ids.append(name)
    return name


def container_options(data,mount):
    return ['--platform','linux/arm64','--pull','never','--network','none','--read-only',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--memory','768m','--cpus','2',
            '--tmpfs','/tmp:rw,nosuid,size=64m','--label',LABEL,'--mount',mount,
            '--mount',f'type=volume,src={data},target=/data']


def helper(image,data,mount,mode,backup=None):
    flags=container_options(data,mount)
    if backup:
        flags+=['--mount',f'type=volume,src={backup},target=/backup']
    return docker('run','--rm',*flags,'--entrypoint','python',image,'/fixture.py',mode,timeout=120)


def service(image,data,suffix,mount,cycles=1,management=False):
    name=TOKEN+'-'+suffix
    flags=container_options(data,mount)
    docker('create','--name',name,*flags,image)
    containers.append(name)
    placement=inspect('container',name)
    assert placement['HostConfig']['NetworkMode']=='none' and not placement['HostConfig']['PortBindings']
    snapshots, probes = [], []
    test = None
    for cycle in range(cycles):
        docker('start',name)
        deadline=time.monotonic()+100
        while time.monotonic()<deadline:
            if docker('exec',name,'python','/fixture.py','ping',required=False,timeout=15).returncode==0:
                break
            if not inspect('container',name)['State']['Running']:
                raise RuntimeError(f'App exited before readiness: {suffix}')
            time.sleep(1)
        else:
            raise RuntimeError(f'App readiness not confirmed: {suffix}')
        snapshots.append(json.loads(docker('exec',name,'python','/fixture.py','inventory').stdout))
        probes.append(json.loads(docker('exec',name,'python','/fixture.py','probe').stdout))
        if management and cycle==cycles-1:
            test=json.loads(docker('exec',name,'python','/fixture.py','management').stdout)
        docker('stop','--time','20',name,timeout=32)
        stop=inspect('container',name)['State']
        assert stop['ExitCode']==0 and stop['Pid']==0 and not stop['OOMKilled'],suffix
    logs=docker('logs',name)
    assert 'forced KILL' not in logs.stderr and 'lifecycle: stopped status=0' in logs.stderr
    (OUTPUT/(suffix+'-startup.log')).write_text(logs.stdout+logs.stderr,encoding='utf-8')
    return snapshots,probes,test


def validate():
    mount=assemble_fixture()
    data,backup,restore=(volume(suffix) for suffix in ('active','backup','restore'))
    helper(ORIGIN,data,mount,'seed')
    old,old_probe,_=service(ORIGIN,data,'baseline',mount)
    assert old[0]['schema']==18 and old[0]['migrations']==list(range(1,19))
    helper(ORIGIN,data,mount,'backup',backup)
    new,new_probe,scope=service(CANDIDATE,data,'upgrade',mount,cycles=2,management=True)
    assert new[0]==new[1] and new_probe[0]==new_probe[1]
    assert new[0]['schema']==19 and new[0]['migrations']==list(range(1,20))
    assert new[0]['history'][:18]==old[0]['history'] and new[0]['history'][18][1]=='mcp_management_scopes'
    for key in ('inventory','integrity','fk_violations','options_sha256','registry_sha256','keyring_sha256','credential_decryption'):
        assert old[0][key]==new[0][key],key
    for key in ('dashboard_summary','tools_sha256','http','mcp_summary','legacy_grant_access','adjusted_sha256'):
        assert old_probe[0][key]==new_probe[0][key],key
    helper(CANDIDATE,data,mount,'idempotence')
    helper(ORIGIN,data,mount,'guard')
    helper(ORIGIN,restore,mount,'restore',backup)
    restored,restored_probe,_=service(ORIGIN,restore,'rollback',mount)
    assert restored==old and restored_probe==old_probe
    return {'status':'PASS','images':[inspect('image',name)['Id'] for name in (ORIGIN,CANDIDATE)],
            'architectures':'ARM64 emulated','network':'none','ports_published':False,
            'baseline':old[0],'upgrade':new[0],'rollback':restored[0],'http_and_mcp':new_probe,
            'restart':'PASS','applied':[19],'reapply':[],'rollback_schema_guard':'PASS','scopes':scope}


try:
    result = validate()
    print(json.dumps({'status':'PASS','schemas':[18,19,18],'tables_preserved':len(result['baseline']['inventory']),
                      'scopes':result['scopes']},ensure_ascii=False))
except BaseException as error:
    result = {'status':'FAIL','error':str(error)}
    for name in containers:
        logs=docker('logs',name,required=False)
        (OUTPUT/(name+'-failure.log')).write_text(logs.stdout+logs.stderr,encoding='utf-8')
    raise
finally:
    (OUTPUT/'upgrade-results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    for name in containers:
        state=inspect('container',name)
        if state['Config']['Labels']['finance.synthetic']!=TOKEN:
            raise RuntimeError('Unexpected container label')
        if state['State']['Running']:
            docker('stop','--time','20',name,timeout=32)
        docker('rm',name)
    for name in volume_ids:
        if inspect('volume',name)['Labels']['finance.synthetic']!=TOKEN:
            raise RuntimeError('Unexpected volume label')
        docker('volume','rm',name)
