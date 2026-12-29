// Prints where the product is at every hold frame, as JSON, for the Python fidelity check.
// Usage: node scripts/boxes.mjs path/to/job.json HookReveal [Collection ...]
import {readFileSync} from 'node:fs';
import {loadTemplates} from './load.mjs';

const [job, ...names] = process.argv.slice(2);
const props = JSON.parse(readFileSync(job, 'utf8'));
const {HOLD_FRAMES, DURATION, productBox, sharpKey} = await loadTemplates();

const out = {};
for (const t of names) {
  const holds = [];
  for (const {frame, products, window} of HOLD_FRAMES[t](props)) {
    for (const product of products) {
      const box = productBox(frame, props, t, product);
      if (!box || box.opacity !== 1) throw new Error(`${t}: product ${product} is not fully visible at frame ${frame}`);
      // A hold must really be a hold: exactly the same place on the frames before and after.
      for (const f of [frame - 2, frame - 1, frame + 1, frame + 2]) {
        if (JSON.stringify(productBox(f, props, t, product)) !== JSON.stringify(box)) {
          throw new Error(`${t}: product ${product} is moving around frame ${frame}`);
        }
      }
      holds.push({frame, product, x: box.x, y: box.y, scale: box.scale, key: sharpKey(box.scale), ...(window ? {window} : {})});
    }
  }
  out[t] = {frames: DURATION[t](props), holds};
}
console.log(JSON.stringify(out));
