import {execFileSync} from 'node:child_process';
import {readFileSync, existsSync} from 'node:fs';
import {dirname, resolve} from 'node:path';

const migrations = JSON.parse(readFileSync('scripts/script-migrations.json', 'utf8'));
const tracked = execFileSync('git', ['ls-files', '-co', '--exclude-standard', '-z'], {encoding:'utf8'}).split('\0');
const files = [...new Set(tracked)].filter(path => existsSync(path) && path.endsWith('.md') &&
  (path.startsWith('docs-public/') || path.startsWith('docs/engineering/') || path === 'docs/README.md' || ['README.md', 'README.en.md'].includes(path)));
const failures = [];
for (const path of files) {
  const prose = readFileSync(path, 'utf8').replace(/```[\s\S]*?```/g, '').replace(/`[^`\n]*`/g, '');
  for (const match of prose.matchAll(/\]\(([^)\s]+)\)/g)) {
    const target = match[1];
    if (/^(?:https?:|mailto:|#)/.test(target)) continue;
    const local = decodeURIComponent(target.split('#')[0]);
    const destination = resolve(dirname(path), local);
    const original = destination.startsWith(process.cwd() + '/') ? destination.slice(process.cwd().length + 1) : '';
    const migrated = migrations[original];
    if (!existsSync(destination) && !(migrated && existsSync(resolve(migrated)))) failures.push(`${path} → ${target}`);
  }
}
if (failures.length) {
  process.stderr.write(failures.join('\n') + '\n');
  process.exitCode = 1;
} else process.stdout.write(`Checked relative links in ${files.length} public documents\n`);
