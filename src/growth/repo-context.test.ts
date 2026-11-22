import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { collectRepoContext } from './repo-context.js';

describe('repo context collector', () => {
  let root: string;
  beforeEach(() => {
    root = mkdtempSync(join(tmpdir(), 'growth-ctx-'));
    mkdirSync(join(root, 'src/growth'), { recursive: true });
    mkdirSync(join(root, 'docs'), { recursive: true });
    writeFileSync(join(root, 'src/growth/one.ts'), 'export const a = 1;\n');
    writeFileSync(join(root, 'src/growth/two.sql'), 'SELECT 1;\n');
    writeFileSync(join(root, 'docs/growth-runtime.md'), '# Growth\nTest doc content\n');
    writeFileSync(join(root, 'secret.env'), 'PASSWORD=1\n');
  });
  afterEach(() => rmSync(root, { recursive: true, force: true }));
  it('lists only allowlisted sources and file contents', () => {
    const ctx = collectRepoContext(root, 4000);
    expect(ctx).toContain('src/growth/one.ts');
    expect(ctx).toContain('src/growth/two.sql');
    expect(ctx).toContain('docs/growth-runtime.md');
    expect(ctx).toContain('Test doc content');
    expect(ctx).not.toContain('secret.env');
    expect(ctx).not.toContain('PASSWORD');
  });
  it('enforces the byte budget with a truncation marker', () => {
    writeFileSync(join(root, 'docs/growth-runtime.md'), 'x'.repeat(2000));
    const ctx = collectRepoContext(root, 300);
    expect(Buffer.byteLength(ctx)).toBeLessThanOrEqual(300);
    expect(ctx).toContain('[truncated]');
  });
  it('does not mark complete context as truncated, including an exact fit', () => {
    const full = collectRepoContext(root);
    expect(full).not.toContain('[truncated]');
    expect(collectRepoContext(root, Buffer.byteLength(full))).toBe(full);
    const shorter = collectRepoContext(root, Buffer.byteLength(full) - 1);
    expect(shorter).toContain('[truncated]');
    expect(Buffer.byteLength(shorter)).toBeLessThanOrEqual(Buffer.byteLength(full) - 1);
  });
  it('preserves UTF-8 boundaries and includes the marker inside the budget', () => {
    writeFileSync(join(root, 'docs/growth-runtime.md'), '\u{1f30d}\u00e9\u4e2d'.repeat(1000));
    for (const budget of [300, 301, 302, 303, 304, 305, 306]) {
      const ctx = collectRepoContext(root, budget);
      expect(Buffer.byteLength(ctx)).toBeLessThanOrEqual(budget);
      expect(ctx).toContain('[truncated]');
      expect(ctx).not.toContain('\ufffd');
    }
  });
  it('supports a marker-only budget', () => {
    expect(collectRepoContext(root, Buffer.byteLength('\n[truncated]'))).toBe('\n[truncated]');
  });
  it('rejects invalid budgets', () => {
    for (const budget of [NaN, Infinity, -1, 0, 1.5, 11, Number.MAX_SAFE_INTEGER + 1]) {
      expect(() => collectRepoContext(root, budget)).toThrow('invalid_context_budget');
    }
  });
  it('rejects a missing repository root', () => {
    expect(() => collectRepoContext(join(root, 'does-not-exist'))).toThrow('invalid_repo_root');
  });
});
