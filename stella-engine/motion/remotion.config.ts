// Settings for every Remotion command run in this folder.
import {existsSync} from 'fs';
import {homedir} from 'os';
import {Config} from '@remotion/cli/config';

// macOS does not let Chrome's helper read files inside Documents, so Stella keeps a copy of
// Remotion's own Chrome in the normal cache folder (scripts/browser.mjs makes it).
const chrome = homedir() + '/Library/Caches/stella-motion/chrome/chrome-headless-shell';
if (existsSync(chrome)) Config.setBrowserExecutable(chrome);
Config.setEntryPoint('src/index.ts');
