import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

// Owner approved this specific development-only advisory on 2026-10-05.
// Do not renew automatically; remove the waiver when an upstream patch exists.
const advisory = 'https://github.com/advisories/GHSA-vfj7-8cjw-p6xm';
const expiry = Date.parse('2026-10-12T03:00:00Z');
const chain = {
  'eslint-config-next': '@next/eslint-plugin-next',
  '@next/eslint-plugin-next': 'fast-glob',
  'fast-glob': 'micromatch',
  'micromatch': 'braces',
};

export function validateAudit(full, production, lock, now = Date.now()) {
  if (full.error || production.error || !full.vulnerabilities || !production.vulnerabilities) {
    throw new Error('Invalid or unsuccessful npm audit response');
  }
  if (Object.keys(production.vulnerabilities).length) {
    throw new Error('Production dependencies contain vulnerabilities');
  }
  const entries = Object.entries(full.vulnerabilities);
  if (!entries.length) return { waived: 0 };
  if (now >= expiry) throw new Error('Development advisory waiver expired');
  for (const [name, item] of entries) {
    if (item.name !== name || item.severity !== 'high' || !item.nodes?.length) {
      throw new Error('Unexpected advisory metadata');
    }
    for (const node of item.nodes) {
      const pkg = lock.packages?.[node];
      if (!pkg || pkg.dev !== true || node !== `node_modules/${name}`) {
        throw new Error('Waiver is restricted to exact development dependency paths');
      }
    }
    if (name === 'braces') {
      if (lock.packages['node_modules/braces'].version !== '3.0.3'
          || item.via?.length !== 1 || item.via[0].url !== advisory
          || item.via[0].name !== 'braces' || item.via[0].severity !== 'high') {
        throw new Error('Unexpected braces version or advisory');
      }
    } else if (!Object.hasOwn(chain, name) || item.via?.length !== 1
               || item.via[0] !== chain[name] || !full.vulnerabilities[chain[name]]) {
      throw new Error('Advisory outside the authorized dependency chain');
    }
  }
  return { waived: entries.length };
}

function audit(cwd, production) {
  const npm = process.platform === 'win32' ? 'npm.cmd' : 'npm';
  const result = spawnSync(npm, ['audit', '--json', ...(production ? ['--omit=dev'] : [])], {
    cwd, encoding: 'utf8', shell: process.platform === 'win32', timeout: 120000,
  });
  if (result.error || ![0, 1].includes(result.status)) throw new Error('npm audit failed');
  const report = JSON.parse(result.stdout);
  if (result.status === 1 && !Object.keys(report.vulnerabilities ?? {}).length) {
    throw new Error('npm audit failed without advisory evidence');
  }
  return report;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const cwd = path.resolve(fileURLToPath(new URL('../web/', import.meta.url)));
    const lock = JSON.parse(readFileSync(path.join(cwd, 'package-lock.json'), 'utf8'));
    const result = validateAudit(audit(cwd, false), audit(cwd, true), lock);
    console.log(`NPM_AUDIT_GATE_OK production=0 authorized_dev_records=${result.waived}`);
    if (result.waived) console.log(`WAIVER ${advisory} expires=2026-10-12T03:00:00Z`);
  } catch (error) {
    console.error(`NPM_AUDIT_GATE_FAILED ${error.message}`);
    process.exitCode = 1;
  }
}
