"""Run synthetic HTTP/MCP measurements and reproduce overload on loopback."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from threading import Thread
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIRequestHandler, make_server

from benchmark_open_finance_adjusted import seed
from finance_v2.http_runtime import ConcurrentWSGIServer
from test_mcp_management import CLIENT, ManagementTests


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def http_server(case):
    with make_server('127.0.0.1',0,case.app,server_class=ConcurrentWSGIServer,handler_class=Quiet) as server:
        thread=Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def call(url,name,args,id=1):
    raw=json.dumps({'jsonrpc':'2.0','method':'tools/call','id':id,
                    'params':{'name':name,'arguments':args}}).encode()
    request=Request(url, data=raw, headers={'Content-Type':'application/json','Authorization':'Bearer '+CLIENT})
    start=perf_counter()
    try:
        with urlopen(request,timeout=30) as response:
            payload=json.load(response)
            outcome='OK' if 'structuredContent' in payload['result'] else 'INVALID_RESPONSE'
    except HTTPError as error:
        content=error.read()
        outcome=json.loads(content)['error']['code'] if content else 'EMPTY_HTTP_'+str(error.code)
    except TimeoutError:
        outcome='CLIENT_TIMEOUT'
    return {'outcome':outcome,'seconds':round(perf_counter()-start,3)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--months',type=int,default=12)
    parser.add_argument('--per-month',type=int,default=250)
    args=parser.parse_args()
    case=ManagementTests()
    case.setUp()
    try:
        _,scope,rows,_=seed(case.fixture,args.months,args.per_month)
        period={key:scope[key] for key in ('start','end','currency')}
        case.fixture.case.fixture.no_network.stop()  # Allow the following loopback calls.
        with http_server(case) as server:
            url=f'http://127.0.0.1:{server.server_port}/mcp'
            for workers in (1,4,8):
                with ThreadPoolExecutor(workers) as executor:
                    results=list(executor.map(lambda id:call(url,'finance_get_adjusted_projection',
                        {**period,'view':'cards','diagnostics':True},id),range(workers)))
                print(json.dumps({'months':args.months,'rows':rows,'parallel':workers,'results':results}),flush=True)
            for _ in range(16):
                assert server._slots.acquire(blocking=False)
            try:
                rejected=call(url,'finance_get_management_context',{})
            finally:
                for _ in range(16):
                    server._slots.release()
            print(json.dumps({'simulated_saturation':rejected,'recovered':call(url,'finance_get_management_context',{})}),flush=True)
    finally:
        case.doCleanups()


if __name__=='__main__':
    main()
