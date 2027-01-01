// Opens Remotion Studio (a live preview in the browser) with the newest Stella job, or a named one.
// Usage: npm run preview            or            npm run preview -- collection-sharma-crockery
import {spawn} from 'node:child_process';
import {existsSync, readdirSync, statSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {here} from './load.mjs';

const jobs = join(here, 'public/jobs');
const all = existsSync(jobs) ? readdirSync(jobs).filter((d) => existsSync(join(jobs, d, 'job.json'))) : [];
all.sort((a, b) => statSync(join(jobs, b, 'job.json')).mtimeMs - statSync(join(jobs, a, 'job.json')).mtimeMs);
const pick = process.argv[2] ?? all[0];
if (!all.includes(pick)) {
  console.log(all.length ? `Choose one of:\n  ${all.join('\n  ')}` : 'Nothing to preview yet. Run stella.py first.');
  process.exit(1);
}
console.log(`Previewing ${pick}. Pick a template on the left. Press Ctrl+C here to stop.`);
const env = {...process.env, NODE_OPTIONS: `--import=${pathToFileURL(join(here, 'scripts/local-only.mjs')).href}`};
const studio = spawn('node_modules/.bin/remotion', ['studio', 'src/index.ts', `--props=public/jobs/${pick}/job.json`], {cwd: here, stdio: 'inherit', env});
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, () => studio.kill());        // stop the preview together with this
studio.on('exit', (code) => process.exit(code ?? 0));
