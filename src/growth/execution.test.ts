import { describe, it, expect, vi } from 'vitest';
import { dispatchExecution, selectExecution } from './execution.js';
import { GrowthWorker } from './worker.js';

function fixture(result='succeeded') {
 const runtime={claim:vi.fn().mockResolvedValue(null),renew:vi.fn(),complete:vi.fn()};
 const executor={runOnce:vi.fn().mockResolvedValue(result)};
 const allowed=vi.fn().mockResolvedValue(true);
 const worker=new GrowthWorker(runtime,{name:'execution-test',executor,executionAllowed:allowed});
 return {runtime,executor,allowed,worker};
}

describe('opt-in execution composition',()=>{
 it('never constructs an executor by default or when off',()=>{
  const create=vi.fn();
  expect(selectExecution(undefined,create)).toBeUndefined();
  expect(selectExecution('off',create)).toBeUndefined();
  expect(create).not.toHaveBeenCalled();
 });
 it('rejects misspelled modes without constructing an executor',()=>{
  const create=vi.fn();
  expect(()=>selectExecution('true',create)).toThrow('invalid_growth_execution_mode');
  expect(create).not.toHaveBeenCalled();
 });
 it('does not bypass existing commerce factory guards',()=>{
  const create=vi.fn(()=>{throw Error('authority_contract_not_reviewed');});
  expect(()=>selectExecution('on',create)).toThrow('authority_contract_not_reviewed');
 });
 it('returns the exact factory-owned process',()=>{
  const process={runOnce:vi.fn(),close:vi.fn()};
  expect(selectExecution('on',()=>process)).toBe(process);
 });
});

describe('real-action dispatcher result semantics',()=>{
 it.each([
  ['succeeded','executed'],['failed','failed'],['retry_scheduled','deferred'],
  ['idle','idle'],['stale','idle'],['already_finalized','idle'],
 ])('maps %s to %s without inventing success',async(input,expected)=>{
  expect(await dispatchExecution({runOnce:async()=>input})).toBe(expected);
 });
 it('rejects unknown, proposal and fabricated profit results',async()=>{
  for(const result of ['completed','proposal_computed','profitable','']) {
   await expect(dispatchExecution({runOnce:async()=>result})).rejects.toThrow('unknown_execution_result');
  }
 });
});

describe('growth worker action integration',()=>{
 it('executes a durable commerce step without completing a proposal',async()=>{
  const f=fixture();
  expect(await f.worker.step()).toBe('executed');
  expect(f.executor.runOnce).toHaveBeenCalledTimes(1);
  expect(f.runtime.claim).not.toHaveBeenCalled();
  expect(f.runtime.complete).not.toHaveBeenCalled();
 });
 it('requires an explicit scheduling-policy check',()=>{
  const f=fixture();
  expect(()=>new GrowthWorker(f.runtime,{name:'test',executor:f.executor})).toThrow('execution_policy_required');
 });
 it('does not dispatch when paused or missing policy permission',async()=>{
  const f=fixture();f.allowed.mockResolvedValue(false);
  expect(await f.worker.step()).toBe('idle');
  expect(f.executor.runOnce).not.toHaveBeenCalled();
  expect(f.runtime.claim).not.toHaveBeenCalled();
 });
 it('fails closed when policy storage is unavailable',async()=>{
  const f=fixture();f.allowed.mockRejectedValue(Error('database unavailable'));
  expect(await f.worker.step()).toBe('failed');
  expect(f.executor.runOnce).not.toHaveBeenCalled();
 });
 it('preserves proposal work when the commerce queue is idle',async()=>{
  const f=fixture('idle');
  f.runtime.claim.mockResolvedValue({id:'run',token:'token'});
  f.runtime.renew.mockResolvedValue(true);f.runtime.complete.mockResolvedValue(true);
  expect(await f.worker.step()).toBe('completed');
  expect(f.runtime.complete).toHaveBeenCalledWith('run','token');
 });
 it('contains execution errors without falsely completing a proposal',async()=>{
  const f=fixture();f.executor.runOnce.mockRejectedValue(Error('provider unavailable'));
  expect(await f.worker.step()).toBe('failed');
  expect(f.runtime.complete).not.toHaveBeenCalled();
 });
 it('backs off on scheduled retries instead of tight looping',async()=>{
  const f=fixture('retry_scheduled');
  const sleep=vi.fn(async()=>worker.stop());
  const worker=new GrowthWorker(f.runtime,{name:'test',executor:f.executor,executionAllowed:f.allowed,sleep,pollMs:100});
  await worker.run();
  expect(sleep).toHaveBeenCalledWith(100);
 });
});
