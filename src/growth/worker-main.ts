import { Pool } from 'pg';
import { GrowthRuntime } from './runtime.js';
import { GrowthWorker } from './worker.js';
import { selectExecution, type ExecutionProcess } from './execution.js';
import { commerceWorkerFromEnvironment } from '../agent-commerce/commerce-worker.js';

// Legacy proposal processing remains the default. Optional service execution
// delegates only admitted jobs to the existing durable commerce authority.
// No purchase, publication, pricing or funding permissions are inferred.
const url = process.env.DATABASE_URL;
if (!url || !/^postgres(ql)?:\/\//.test(url)) throw new Error('DATABASE_URL_required');
if (process.env.GROWTH_WORKER !== 'on') throw new Error('GROWTH_WORKER_not_enabled');
const pool = new Pool({ connectionString: url, max: 2, connectionTimeoutMillis: 5000, statement_timeout: 10000 });
let execution:ExecutionProcess|undefined;
let worker:GrowthWorker|undefined;
let stopping=false;
const shutdown=()=>{if(!stopping){stopping=true;worker?.stop();}};
try {
 execution=selectExecution(process.env.GROWTH_EXECUTION,()=>commerceWorkerFromEnvironment());
 worker=new GrowthWorker(new GrowthRuntime(pool), {
  name:process.env.GROWTH_WORKER_NAME??'local-worker',
  pollMs:Number(process.env.GROWTH_WORKER_POLL_MS??2000),
  executor:execution,
  executionAllowed:async()=>{
   const p=await pool.query('SELECT paused FROM growth_runtime.policy');
   return p.rows.length===1 && p.rows[0].paused===false;
  },
 });
 process.once('SIGINT',shutdown);
 process.once('SIGTERM',shutdown);
 await worker.run();
} finally {
 process.removeListener('SIGINT',shutdown);
 process.removeListener('SIGTERM',shutdown);
 await Promise.allSettled([pool.end(),execution?.close()]);
}
