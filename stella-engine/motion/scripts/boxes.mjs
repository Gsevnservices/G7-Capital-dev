// Prints where the product is at every hold frame, as JSON, for the Python fidelity check.
// Usage: node scripts/boxes.mjs path/to/job.json HookReveal [Collection ...]
import {readFileSync} from 'node:fs';
import {loadTemplates} from './load.mjs';

const [job, ...names] = process.argv.slice(2);
const props = JSON.parse(readFileSync(job, 'utf8'));
const {HOLD_FRAMES, DURATION, groundGaps, productBox, restPlace, sharpKey} = await loadTemplates();

const out = {};
for (const t of names) {
  const holds = [];
  for (const {frame, products, window, label} of HOLD_FRAMES[t](props)) {
    for (const product of products) {
      const box = productBox(frame, props, t, product);
      if (!box || box.opacity !== 1) throw new Error(`${t}: product ${product} is not fully visible at frame ${frame}`);
      // A hold must really be a hold: exactly the same place on the frames before and after.
      for (const f of [frame - 2, frame - 1, frame + 1, frame + 2]) {
        if (JSON.stringify(productBox(f, props, t, product)) !== JSON.stringify(box)) {
          throw new Error(`${t}: product ${product} is moving around frame ${frame}`);
        }
      }
      holds.push({frame, product, x: box.x, y: box.y, scale: box.scale, key: sharpKey(box.scale), ...(window ? {window} : {}), ...(label ? {label} : {})});
    }
  }
  out[t] = {frames: DURATION[t](props), holds};
  if (t === 'Cinematic') {                          // an item must never float: its base stays on the set's surface
    const gaps = groundGaps(props);
    const worst = gaps.reduce((a, b) => (b.gap > a.gap ? b : a));
    if (!(worst.gap <= 2)) throw new Error(`Cinematic: the item is ${worst.gap.toFixed(1)}px off its surface at frame ${worst.frame}`);
    const {baseY, tableEdgeY} = props.scene;
    if (tableEdgeY !== null && tableEdgeY > baseY - 10) throw new Error(`Cinematic: the item stands behind the table's edge`);
    const p = props.products[0];
    out[t].ground = {frames_checked: gaps.length, worst_gap_px: Number(worst.gap.toFixed(2))};
    out[t].rest = restPlace({w: p.w, h: p.h, pad: p.pad, item: props.item});
  }
}
console.log(JSON.stringify(out));
