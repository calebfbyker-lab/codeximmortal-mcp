import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';

const DIR_ALLOWLIST = ['src/growth'];
const FILE_ALLOWLIST = ['docs/growth-runtime.md', 'docs/growth-postgres-verification.md'];
const TRUNCATED = '\n[truncated]';

export function collectRepoContext(root: string = process.cwd(), budget = 12000): string {
  const markerBytes = Buffer.byteLength(TRUNCATED);
  if (!Number.isSafeInteger(budget) || budget < markerBytes) throw Error('invalid_context_budget');
  let base: string;
  try {
    base = resolve(root);
    if (!statSync(base).isDirectory()) throw Error('invalid_repo_root');
  } catch { throw Error('invalid_repo_root'); }
  const parts: string[] = [];
  parts.push('Repository facts (read-only, allowlisted):');
  for (const dir of DIR_ALLOWLIST) {
    try {
      const entries = readdirSync(join(base, dir)).filter(name => /\.(ts|sql)$/.test(name)).sort();
      parts.push(`Files in ${dir}:`);
      for (const name of entries) {
        const size = statSync(join(base, dir, name)).size;
        parts.push(`- ${dir}/${name} (${size} bytes)`);
      }
    } catch { parts.push(`Files in ${dir}: [unavailable]`); }
  }
  for (const rel of FILE_ALLOWLIST) {
    parts.push(`--- ${rel} ---`);
    try { parts.push(readFileSync(join(base, rel), 'utf8')); }
    catch { parts.push('[unavailable]'); }
  }
  const out = parts.join('\n');
  const bytes = Buffer.from(out, 'utf8');
  if (bytes.length <= budget) return out;
  let end = budget - markerBytes;
  // Do not end inside a UTF-8 code point or allocate replacement characters.
  while (end > 0 && (bytes[end] & 0xc0) === 0x80) end--;
  return bytes.subarray(0, end).toString('utf8') + TRUNCATED;
}
