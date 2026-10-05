import test from 'node:test';
import assert from 'node:assert/strict';
import { validateAudit } from './npm_audit_gate.mjs';

function fixture() {
  return {
    full: { vulnerabilities: { braces: {
      name: 'braces', severity: 'high', nodes: ['node_modules/braces'],
      via: [{ name: 'braces', severity: 'high',
        url: 'https://github.com/advisories/GHSA-vfj7-8cjw-p6xm' }],
    } } },
    prod: { vulnerabilities: {} },
    lock: { packages: { 'node_modules/braces': { version: '3.0.3', dev: true } } },
  };
}
const now = Date.parse('2026-10-05T12:00:00Z');
test('only the approved dev advisory is accepted', () => {
  const f = fixture(); assert.equal(validateAudit(f.full, f.prod, f.lock, now).waived, 1);
});
for (const [name, mutate] of [
  ['production exposure', f => { f.prod.vulnerabilities = f.full.vulnerabilities; }],
  ['dependency not dev-only', f => { f.lock.packages['node_modules/braces'].dev = false; }],
  ['other advisory', f => { f.full.vulnerabilities.braces.via[0].url += '-other'; }],
  ['changed version', f => { f.lock.packages['node_modules/braces'].version = '3.0.4'; }],
  ['severity escalation', f => { f.full.vulnerabilities.braces.severity = 'critical'; }],
  ['unknown dependency', f => { f.full.vulnerabilities.other = { name: 'other', severity:'high', nodes:['node_modules/other'] }; }],
  ['invalid response', f => { f.full.error = { code: 'NETWORK' }; }],
]) test(`rejects ${name}`, () => {
  const f = fixture(); mutate(f); assert.throws(() => validateAudit(f.full, f.prod, f.lock, now));
});
test('waiver expires and an empty clean report still passes', () => {
  const f = fixture(); assert.throws(() => validateAudit(f.full, f.prod, f.lock, Date.parse('2026-10-13')));
  assert.equal(validateAudit({ vulnerabilities:{} }, f.prod, f.lock, Date.parse('2026-10-13')).waived, 0);
});
