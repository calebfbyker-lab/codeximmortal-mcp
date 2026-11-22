export interface ServiceExecutor { runOnce(): Promise<string> }
export interface ExecutionProcess extends ServiceExecutor { close(): Promise<void> }
export type ExecutionStep = 'idle' | 'executed' | 'failed' | 'deferred';

// No authority is created here: the factory must enforce its own enablement,
// identity, database and provider configuration (the commerce factory does).
export function selectExecution(mode: string | undefined, factory: () => ExecutionProcess): ExecutionProcess | undefined {
 if (mode === undefined || mode === 'off') return undefined;
 if (mode !== 'on') throw Error('invalid_growth_execution_mode');
 return factory();
}

// Only a newly succeeded durable job is a successful execution. A proposal,
// retry, stale lease or already-finalized result is never reported as one.
export async function dispatchExecution(executor: ServiceExecutor): Promise<ExecutionStep> {
 const result = await executor.runOnce();
 switch (result) {
  case 'succeeded': return 'executed';
  case 'idle': case 'stale': case 'already_finalized': return 'idle';
  case 'retry_scheduled': return 'deferred';
  case 'failed': return 'failed';
  default: throw Error('unknown_execution_result');
 }
}
