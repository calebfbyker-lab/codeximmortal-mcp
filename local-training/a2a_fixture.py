"""Opt-in fixture A2A adapter composed with the local console. UNCERTIFIED subset."""
import argparse
import hmac
import importlib.metadata
import json
import secrets
import threading
from delegation_kernel import Kernel


class Codec:
    def __init__(self):
        if importlib.metadata.version('a2a-sdk')!='1.3.1':
            raise RuntimeError('Install the pinned requirements-a2a-fixture.txt in a dedicated environment')
        from a2a import types
        from google.protobuf.json_format import ParseDict, MessageToDict, ParseError
        self.types,self.parse,self.dump,self.parse_error=types,ParseDict,MessageToDict,ParseError

    def convert(self,name,data):
        try: value=self.parse(data,getattr(self.types,name)(),ignore_unknown_fields=False)
        except self.parse_error as exc: raise ValueError('Invalid '+name+' schema') from exc
        return self.dump(value,preserving_proto_field_name=False)

    def card(self,port):
        return self.convert('AgentCard',{
            'name':'CodexImmortal Fixture Gateway',
            'description':'Synthetic fixture only. No model calls, repository access, training or spawning.',
            'version':'0.1.0',
            'supportedInterfaces':[{'url':'http://127.0.0.1:'+str(port)+'/a2a',
              'protocolBinding':'JSONRPC','protocolVersion':'1.0'}],
            'capabilities':{'streaming':False,'pushNotifications':False,'extendedAgentCard':False},
            'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],
            'securitySchemes':{'localBearer':{'httpAuthSecurityScheme':{'scheme':'Bearer'}}},
            'securityRequirements':[{'schemes':{'localBearer':{'list':[]}}}],
            'skills':[{'id':'fixture.review','name':'Review synthetic fixture',
              'description':'Validate durable routing using three deterministic fixture stages.',
              'tags':['fixture','read-only'],'inputModes':['application/json'],
              'outputModes':['application/json']}]})


def dispatch(kernel,codec,owner,body):
    rid=body.get('id') if isinstance(body,dict) else None
    def error(code,text): return {'jsonrpc':'2.0','id':rid,'error':{'code':code,'message':text}}
    if not isinstance(body,dict) or set(body)!={'jsonrpc','id','method','params'}:
        return error(-32600,'Request object with id required; batching and notifications disabled')
    if body['jsonrpc']!='2.0' or isinstance(rid,bool) or not isinstance(rid,(str,int)):
        return error(-32600,'Invalid request')
    params=body['params']
    if not isinstance(params,dict): return error(-32602,'Invalid params')
    method=body['method']
    try:
        if method=='SendMessage':
            codec.convert('SendMessageRequest',params)
            if set(params)!={'message','configuration'} or params['configuration']!={'returnImmediately':True}:
                raise ValueError('Fixture requires only message and returnImmediately=true configuration')
            task=kernel.submit(owner,params['message'])
            result=codec.convert('SendMessageResponse',{'task':task})
        elif method=='GetTask':
            codec.convert('GetTaskRequest',params)
            if set(params)!={'id'} or not isinstance(params['id'],str): raise ValueError('Task id required')
            result=codec.convert('Task',kernel.get(owner,params['id']))
        else: return error(-32601,'Method not implemented in fixture profile')
        return {'jsonrpc':'2.0','id':rid,'result':result}
    except LookupError: return error(-32001,'Task unavailable')
    except ValueError as exc: return error(-32602,str(exc)[:180])


class Worker(threading.Thread):
    """Single sequential worker. Reports failure instead of dying silently."""
    MAX_CONSECUTIVE_FAILURES = 5

    def __init__(self,kernel,interval=.2):
        super().__init__(daemon=False,name='a2a-fixture-worker')
        self.kernel,self.interval=kernel,interval
        self.halt=threading.Event()
        self._lock=threading.Lock()
        self._state='starting';self._failures=0;self._last_error=None

    def run(self):
        with self._lock: self._state='running'
        while not self.halt.wait(self.interval):
            try:
                self.kernel.step()
                with self._lock: self._failures=0
            except Exception as exc:
                with self._lock:
                    self._failures+=1;self._last_error=type(exc).__name__
                    if self._failures>=self.MAX_CONSECUTIVE_FAILURES:
                        self._state='stopped_after_errors';return
        with self._lock: self._state='stopped'

    def stop(self): self.halt.set()

    def health(self):
        with self._lock:
            error=self._last_error or self.kernel.last_error
            return {'worker':self._state,'lastError':error,'consecutiveFailures':self._failures}


PANEL=r"""<section id="delegation-panel"><h2>Delegation fixture</h2>
<p>UNCERTIFIED · A2A 1.0 target · MCP 2026-07-28 adapter disabled. Synthetic worker only; no Llama delegation, repository access or training.</p>
<p id="fixture-health" role="status">Worker status unavailable until connected.</p>
<button id="fixture-submit">Run synthetic fixture</button> <button id="fixture-refresh">Refresh task</button>
<pre id="fixture-state" role="status">No task submitted. Use the console token above.</pre></section>
<script>(()=>{const el=id=>document.getElementById(id);let task=null,pending=null,live=false;
async function rpc(method,params){const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),10000);try{const r=await fetch('/api/delegation',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+el('token').value},body:JSON.stringify({jsonrpc:'2.0',id:crypto.randomUUID(),method,params}),signal:ctl.signal});const d=await r.json();if(!r.ok)throw Error('HTTP '+r.status);if(d.error)throw Error(d.error.message);return d.result;}finally{clearTimeout(timer);}}
el('connect').addEventListener('click',()=>{live=true;});
async function beat(){try{if(live){const h=await rpc('Health',{});el('fixture-health').textContent='Worker: '+h.worker+' · tasks '+JSON.stringify(h.tasks)+(h.lastError?' · last error: '+h.lastError:'');}}catch(e){el('fixture-health').textContent='Worker status unavailable: '+e.message;}finally{setTimeout(beat,3000);}}beat();
el('fixture-submit').onclick=async()=>{el('fixture-submit').disabled=true;try{if(!pending)pending={messageId:crypto.randomUUID(),role:'ROLE_USER',parts:[{mediaType:'application/json',data:{operation:'fixture.review',objective:'Validate synthetic routing',contextBundleId:'fixture.console.v1'}}]};const r=await rpc('SendMessage',{message:pending,configuration:{returnImmediately:true}});task=r.task.id;pending=null;el('fixture-state').textContent=JSON.stringify(r,null,2);}catch(e){el('fixture-state').textContent='Submission uncertain or rejected: '+e.message+'. The same message ID is retained for a manual retry.';}finally{el('fixture-submit').disabled=false;}};
el('fixture-refresh').onclick=async()=>{if(!task)return;try{el('fixture-state').textContent=JSON.stringify(await rpc('GetTask',{id:task}),null,2);}catch(e){el('fixture-state').textContent='Refresh failed: '+e.message;}};})();</script>"""


def attach(server,kernel,codec,console_token,a2a_token,health=None):
    parent=server.RequestHandlerClass
    card=codec.card(server.server_port)
    class Handler(parent):
        def do_GET(self):
            if self.path=='/.well-known/agent-card.json':
                if self.headers.get('Host')!=self.host(): return self.reply(403,{'error':'Host rejected'})
                return self.reply(200,card)
            return super().do_GET()

        def do_POST(self):
            if self.path not in ('/a2a','/api/delegation'): return super().do_POST()
            if self.headers.get('Host')!=self.host(): return self.reply(403,{'error':'Host rejected'})
            origin=self.headers.get('Origin')
            if origin and origin!='http://'+self.host(): return self.reply(403,{'error':'Origin rejected'})
            dashboard=self.path=='/api/delegation'
            if dashboard and origin!='http://'+self.host(): return self.reply(403,{'error':'Origin required'})
            secret=console_token if dashboard else a2a_token
            if not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+secret).encode()):
                return self.reply(401,{'error':'Unauthorized'})
            if not dashboard and self.headers.get('A2A-Version')!='1.0':
                return self.reply(400,{'error':'A2A-Version: 1.0 required'})
            if self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):
                return self.reply(400,{'error':'Invalid framing or content type'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=8192: raise ValueError('Body must contain 1-8192 bytes')
                body=json.loads(self.rfile.read(n),parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Non-finite JSON')))
            except (ValueError,UnicodeError): return self.reply(400,{'error':'Invalid JSON body'})
            if dashboard and isinstance(body,dict) and body.get('method')=='Health':
                status=health() if health else {'worker':'unavailable','tasks':{}}
                return self.reply(200,{'jsonrpc':'2.0','id':body.get('id'),'result':status})
            try: result=dispatch(kernel,codec,'local-owner',body)
            except Exception: return self.reply(500,{'error':'Internal fixture error; inspect operator diagnostics'})
            return self.reply(200,result)
    server.RequestHandlerClass=Handler
    return server


def guard_disconnects(server):
    """Wrap reply() so client disconnects do not raise tracebacks."""
    import chat_workspace as workspace
    parent=server.RequestHandlerClass
    class Handler(parent):
        reply=workspace.disconnect_safe(parent.reply)
    server.RequestHandlerClass=Handler
    return server


class FixtureApp:
    """Explicit composition: console server + disconnect guard + A2A routes + one worker."""
    def __init__(self,supervisor,chat,codec,port,token=None,interval=.2,panel=None):
        import chat_console as base
        import chat_workspace as workspace
        self.kernel=Kernel(supervisor.home/'delegation-fixture.sqlite3')
        self.worker=Worker(self.kernel,interval)
        try:
            # chat_console reads this module global per request; it is the only global set here.
            base.PANEL=panel if panel is not None else workspace.PANEL+PANEL
            self.server,self.console_token=base.make_server(supervisor,chat,port,token)
            guard_disconnects(self.server)
            self.a2a_token=secrets.token_urlsafe(32)
            attach(self.server,self.kernel,codec,self.console_token,self.a2a_token,health=self.health)
            self.worker.start()
        except Exception:
            self.kernel.close();raise

    def health(self):
        status=self.worker.health()
        status['tasks']=self.kernel.counts()
        return status

    def close(self):
        self.worker.stop()
        if self.worker.is_alive(): self.worker.join()
        self.server.server_close()
        self.kernel.close()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',required=True);p.add_argument('--port',type=int,default=8767)
    p.add_argument('--idle-timeout',type=int,default=180);p.add_argument('--total-timeout',type=int,default=600)
    p.add_argument('--think',choices=('default','off','on'),default='default')
    a=p.parse_args(argv)
    if not 1<=a.port<=65535: p.error('Invalid port')
    if not 10<=a.idle_timeout<=a.total_timeout<=1800: p.error('Require 10 <= idle timeout <= total timeout <= 1800')
    try: codec=Codec()
    except (ImportError,importlib.metadata.PackageNotFoundError,RuntimeError) as exc:
        raise SystemExit('A2A fixture dependency unavailable: '+str(exc))
    import lab
    import chat_console as base
    import chat_reliable as reliable
    import lock_diagnostics
    from dashboard_v2 import workspace
    c=lab.config()
    problem=lock_diagnostics.describe(c['home']/'companion.lock')
    if problem: raise SystemExit(problem)
    try:
        with workspace(c):
            supervisor=base.console.Supervisor(c['home'])
            chat=reliable.ReliableChat(c['home'],a.model,a.idle_timeout,a.total_timeout,a.think)
            try:
                app=FixtureApp(supervisor,chat,codec,a.port)
                try:
                    print('Open http://127.0.0.1:'+str(a.port)+' ; private console token: '+app.console_token,flush=True)
                    print('Private A2A fixture token (separate from console): '+app.a2a_token,flush=True)
                    print('Chat model '+a.model+'. Delegation panel uses only the synthetic fixture worker.',flush=True)
                    try: app.server.serve_forever()
                    except KeyboardInterrupt: print('Waiting for bounded work to finish.',flush=True)
                finally: app.close()
            finally: chat.close();supervisor.close()
    except ValueError as exc: raise SystemExit(str(exc))


if __name__=='__main__': main()
