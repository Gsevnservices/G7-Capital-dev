// Reports where every text is on the first, last and hold frames, and where the product is, as JSON. No pictures are saved.
// Usage: node scripts/audit.mjs job.json HookReveal [OfferBlast ...]          add --every=5 to also check every 5th frame
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {openBrowser, renderFrames, selectComposition} from '@remotion/renderer';
import {chrome} from './browser.mjs';
import {here, loadTemplates} from './load.mjs';

const every = Number(process.argv.find((a) => a.startsWith('--every='))?.slice(8) ?? 0);
const [job, ...names] = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const inputProps = {...JSON.parse(readFileSync(job, 'utf8')), audit: true};
const {HOLD_FRAMES, productAreas} = await loadTemplates();
const serveUrl = join(here, 'build');
const puppeteerInstance = await openBrowser('chrome', {browserExecutable: chrome, logLevel: 'error', chromiumOptions: {gl: 'angle'}});
const common = {puppeteerInstance, chromiumOptions: {gl: 'angle'}, serveUrl, inputProps, browserExecutable: chrome, logLevel: 'error'};

const out = {};
for (const id of names) {
  const composition = await selectComposition({...common, id});
  const holds = Object.fromEntries(HOLD_FRAMES[id](inputProps).map((h) => [h.frame, h.products]));
  const seen = {};
  const last = composition.durationInFrames - 1;
  const ranges = [0, ...Object.keys(holds).map(Number), last].filter((f, i, a) => a.indexOf(f) === i).map((f) => ({frameRange: [f, f], concurrency: 1}));
  if (every) ranges.push({frameRange: [0, last], everyNthFrame: every, concurrency: 4});
  for (const range of ranges) {
    await renderFrames({
      ...common, composition, imageFormat: 'none', outputDir: null, ...range, onStart: () => {}, onFrameUpdate: () => {},
      onBrowserLog: ({text}) => {
        if (!text.startsWith('AUDIT')) return;
        const {frame, all} = JSON.parse(text.slice(5));
        seen[frame] = {texts: all, hold: frame in holds,
          products: productAreas(frame, inputProps, id).map((box, index) => ({index, box}))};
      },
    });
  }
  out[id] = {total: composition.durationInFrames, frames: seen};
}
await puppeteerInstance.close({silent: true});
process.stdout.write(JSON.stringify(out), () => process.exit(0));   // leave only when all is written
