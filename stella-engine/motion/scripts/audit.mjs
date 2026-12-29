// Reports where every text is on the first, last and hold frames, and where the product is, as JSON. No pictures are saved.
// Usage: node scripts/audit.mjs job.json HookReveal [OfferBlast ...]
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {openBrowser, renderFrames, selectComposition} from '@remotion/renderer';
import {chrome} from './browser.mjs';
import {here, loadTemplates} from './load.mjs';

const [job, ...names] = process.argv.slice(2);
const inputProps = {...JSON.parse(readFileSync(job, 'utf8')), audit: true};
const {HOLD_FRAMES, productBox} = await loadTemplates();
const serveUrl = join(here, 'build');
const puppeteerInstance = await openBrowser('chrome', {browserExecutable: chrome, logLevel: 'error'});
const common = {puppeteerInstance, serveUrl, inputProps, browserExecutable: chrome, logLevel: 'error'};

const out = {};
for (const id of names) {
  const composition = await selectComposition({...common, id});
  const holds = Object.fromEntries(HOLD_FRAMES[id](inputProps).map((h) => [h.frame, h.products]));
  const seen = {};
  for (const f of [...new Set([0, ...Object.keys(holds).map(Number), composition.durationInFrames - 1])]) {
    await renderFrames({
      ...common, composition, imageFormat: 'none', outputDir: null, concurrency: 1, frameRange: [f, f], onStart: () => {}, onFrameUpdate: () => {},
      onBrowserLog: ({text}) => {
        if (!text.startsWith('AUDIT')) return;
        const {frame, all} = JSON.parse(text.slice(5));
        seen[frame] = {texts: all, hold: frame in holds,
          products: inputProps.products.flatMap((p, i) => {
            const b = productBox(frame, inputProps, id, i);
            const m = b && p.pad * b.scale;
            return b ? [{index: i, box: [b.x + m, b.y + m, b.x + p.w * b.scale - m, b.y + p.h * b.scale - m]}] : [];
          })};
      },
    });
  }
  out[id] = {total: composition.durationInFrames, frames: seen};
}
await puppeteerInstance.close({silent: true});
process.stdout.write(JSON.stringify(out), () => process.exit(0));   // leave only when all is written
