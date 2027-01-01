// Puts Remotion's own Chrome where macOS lets it run (see remotion.config.ts). Safe to repeat.
import {execFileSync} from 'node:child_process';
import {cpSync, existsSync, mkdirSync, readdirSync, renameSync} from 'node:fs';
import {homedir} from 'node:os';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = join(dirname(fileURLToPath(import.meta.url)), '..');
const target = join(homedir(), 'Library/Caches/stella-motion/chrome');
export const chrome = join(target, 'chrome-headless-shell');

if (!existsSync(chrome)) {
  execFileSync('node_modules/.bin/remotion', ['browser', 'ensure', '--log=error'], {cwd: here, stdio: 'inherit'});
  const root = join(here, 'node_modules/.remotion/chrome-headless-shell');
  const found = readdirSync(root, {recursive: true}).find((p) => String(p).endsWith('/chrome-headless-shell'));
  if (!found) throw new Error('Remotion did not download its Chrome');
  mkdirSync(dirname(target), {recursive: true});
  cpSync(dirname(join(root, String(found))), target + '.new', {recursive: true});   // copy fully, then swap in
  renameSync(target + '.new', target);
}
