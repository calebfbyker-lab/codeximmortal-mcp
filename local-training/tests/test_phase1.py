"""Phase 1 stabilization tests: worker failure, lock diagnostics, explicit composition."""
import http.client
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest

import psutil

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import a2a_fixture
import chat_console
import agent_console
import lock_diagnostics
from delegation_kernel import Kernel
from test_delegation_fixture import Double, message, request

INSERTION_MARKER='<section><h2>Execution controls</h2>'


def wait_for(predicate,timeout=5.0):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        value=predicate()
        if value: return value
        time.sleep(0.02)
    return None


class KernelFailureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.k=Kernel(pathlib.Path(self.tmp.name)/'tasks.db')
    def tearDown(self): self.k.close();self.tmp.cleanup()
    def test_execution_error_fails_task_without_stranding_it(self):
        def boom(tid): raise RuntimeError('secret detail must not leak')
        self.k._execute=boom
        task=self.k.submit('alice',message())
        self.assertTrue(self.k.step())
        done=self.k.get('alice',task['id'])
        self.assertEqual(done['status']['state'],'TASK_STATE_FAILED')
        data=done['artifacts'][0]['parts'][0]['data']
        self.assertEqual(data['reason'],'worker error: RuntimeError')
        self.assertNotIn('secret',json.dumps(done))
        self.assertFalse(data['applied']);self.assertFalse(data['trainingPerformed'])
        self.assertEqual(self.k.last_error,'RuntimeError')
        self.assertFalse(self.k.step())
    def test_counts(self):
        self.k.submit('alice',message('a'));self.k.submit('alice',message('b'))
        self.k.step()
        self.assertEqual(self.k.counts(),{'COMPLETED':1,'SUBMITTED':1})


class WorkerTests(unittest.TestCase):
    def test_worker_reports_stop_after_repeated_infrastructure_errors(self):
        class Broken:
            last_error=None
            def step(self): raise OSError('disk')
        w=a2a_fixture.Worker(Broken(),interval=0.005);w.start()
        self.assertTrue(wait_for(lambda:w.health()['worker']=='stopped_after_errors'))
        health=w.health();w.join(2)
        self.assertEqual(health['lastError'],'OSError')
        self.assertGreaterEqual(health['consecutiveFailures'],5)
        self.assertFalse(w.is_alive())
    def test_worker_recovers_after_transient_errors(self):
        class Flaky:
            last_error=None;calls=0
            def step(self):
                self.calls+=1
                if self.calls<=2: raise OSError('transient')
                return False
        k=Flaky();w=a2a_fixture.Worker(k,interval=0.005);w.start()
        self.assertTrue(wait_for(lambda:k.calls>=6))
        health=w.health()
        w.stop();w.join(2)
        self.assertEqual(health['worker'],'running')
        self.assertEqual(health['consecutiveFailures'],0)
        self.assertEqual(w.health()['worker'],'stopped')


class LockDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.lock=pathlib.Path(self.tmp.name)/'companion.lock'
    def tearDown(self): self.tmp.cleanup()
    def write(self,**data): self.lock.write_text(json.dumps(data))
    def test_absent(self): self.assertIsNone(lock_diagnostics.describe(self.lock))
    def test_live_pid(self):
        self.write(pid=os.getpid(),started=time.time())
        text=lock_diagnostics.describe(self.lock)
        self.assertTrue(text.startswith('Workspace locked.'))
        self.assertIn('is running',text);self.assertIn('Do not delete',text)
    def test_absent_pid(self):
        pid=next(p for p in range(4000000,4001000) if not psutil.pid_exists(p))
        self.write(pid=pid,started=time.time())
        text=lock_diagnostics.describe(self.lock)
        self.assertIn('not running',text);self.assertIn('remove only that file manually',text)
    def test_reused_pid(self):
        created=psutil.Process(os.getpid()).create_time()
        self.write(pid=os.getpid(),started=created-1000)
        self.assertIn('different process',lock_diagnostics.describe(self.lock))
    def test_unreadable_and_invalid(self):
        for content in ('','{','{"pid":"x"}','{"pid":-4}','[]'):
            self.lock.write_text(content)
            self.assertIn('unreadable',lock_diagnostics.describe(self.lock))
    def test_never_modifies_lock(self):
        self.write(pid=os.getpid(),started=time.time())
        before=self.lock.read_bytes();lock_diagnostics.describe(self.lock)
        self.assertEqual(before,self.lock.read_bytes())


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.old_panel=chat_console.PANEL
        self.tmp=tempfile.TemporaryDirectory();home=pathlib.Path(self.tmp.name)
        self.supervisor=agent_console.Supervisor(home);self.chat=chat_console.Chat(home,'test-model')
        self.app=a2a_fixture.FixtureApp(self.supervisor,self.chat,Double(),0,token='console-test',interval=0.02)
        self.port=self.app.server.server_port
        self.thread=threading.Thread(target=self.app.server.serve_forever);self.thread.start()
    def tearDown(self):
        self.app.server.shutdown();self.thread.join();self.app.close()
        self.chat.close();self.supervisor.close();self.tmp.cleanup()
        chat_console.PANEL=self.old_panel
    def http(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=3)
        try:
            c.request(method,path,body,headers or {});r=c.getresponse();return r.status,r.read()
        finally: c.close()
    def dashboard(self,method,params=None):
        body=json.dumps({'jsonrpc':'2.0','id':'d1','method':method,'params':params or {}})
        status,raw=self.http('POST','/api/delegation',body,{'Content-Type':'application/json',
            'Authorization':'Bearer console-test','Origin':'http://127.0.0.1:%d'%self.port})
        return status,json.loads(raw)
    def a2a(self,body,token=None):
        return self.http('POST','/a2a',json.dumps(body),{'Content-Type':'application/json',
            'Authorization':'Bearer '+(token or self.app.a2a_token),'A2A-Version':'1.0'})
    def test_page_contains_console_chat_and_fixture_panels(self):
        status,raw=self.http('GET','/');page=raw.decode()
        self.assertEqual(status,200)
        self.assertIn('Delegation fixture',page);self.assertIn('chat-panel',page)
        self.assertIn(INSERTION_MARKER,page)
        self.assertLess(page.index('Delegation fixture'),page.index(INSERTION_MARKER))
    def test_health_requires_console_token_and_reports_worker(self):
        status,body=self.dashboard('Health')
        self.assertEqual(status,200);self.assertEqual(body['result']['worker'],'running')
        self.assertEqual(body['result']['tasks'],{})
        status,_=self.http('POST','/api/delegation',json.dumps({'jsonrpc':'2.0','id':1,'method':'Health','params':{}}),
            {'Content-Type':'application/json','Authorization':'Bearer '+self.app.a2a_token,
             'Origin':'http://127.0.0.1:%d'%self.port})
        self.assertEqual(status,401)
    def test_a2a_token_separation_and_roundtrip_through_real_chain(self):
        status,_=self.a2a(request(),token='console-test');self.assertEqual(status,401)
        status,raw=self.a2a(request());self.assertEqual(status,200)
        tid=json.loads(raw)['result']['task']['id']
        def completed():
            _,raw=self.a2a(request('GetTask',{'id':tid}))
            return json.loads(raw)['result']['status']['state']=='TASK_STATE_COMPLETED'
        self.assertTrue(wait_for(completed))
        _,body=self.dashboard('Health');self.assertEqual(body['result']['tasks'],{'COMPLETED':1})
    def test_existing_console_routes_still_reachable(self):
        status,raw=self.http('POST','/api/chat/status',b'{}',{'Content-Type':'application/json',
            'Authorization':'Bearer console-test','Origin':'http://127.0.0.1:%d'%self.port,'Content-Length':'2'})
        self.assertEqual(status,200);self.assertEqual(json.loads(raw)['model'],'test-model')
        status,raw=self.http('GET','/.well-known/agent-card.json')
        self.assertEqual(status,200);self.assertEqual(json.loads(raw)['name'],'explicit-test-double')
    def test_reply_is_disconnect_guarded(self):
        self.assertTrue(hasattr(self.app.server.RequestHandlerClass.reply,'__wrapped__'))


if __name__=='__main__': unittest.main()
