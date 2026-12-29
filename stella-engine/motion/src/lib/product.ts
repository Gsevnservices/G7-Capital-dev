// THE PRODUCT RULE. The product may only be moved, resized evenly and faded. This file is the only
// place that decides where it is. The templates draw it here, and the fidelity check looks for it here.
import {cinemaTimes, collectionTimes, easeIn, easeOut, hookTimes, offerTimes, ramp, settle, shake, smooth} from './timing';
import type {Product, Props, Template} from './types';

export type Box = {x: number; y: number; scale: number; opacity: number; lift: number};
export type Area = [number, number, number, number];                     // left, top, right, bottom
export type Hold = {frame: number; products: number[]; window?: Area};   // which products to check when; window = a close-up's area

const MAX_UPSCALE = 2;                                                   // more would look blurry
export const PUSH = 1.25;                                                // the "second angle" in HookReveal

// Areas for the product. Text has its own areas, so the two never meet at a hold.
export const HOOK_AREA: Area = [140, 540, 940, 1232];
export const OFFER_AREA: Area = [140, 560, 940, 1232];
export const SHOW_AREA: Area = [110, 430, 970, 1232];

/** Largest even fit in an area: standing on its floor, or centred for things that hang. Whole pixels. */
const fit = (p: Product, [l, t, r, b]: Area, hang: boolean, limit = MAX_UPSCALE): Box => {
  const w = p.w - 2 * p.pad;
  const h = p.h - 2 * p.pad;
  const s = Math.min((r - l) / w, (b - t) / h, limit);
  return {
    x: Math.round((l + r) / 2 - (w / 2 + p.pad) * s),
    y: Math.round(hang ? (t + b) / 2 - (h / 2 + p.pad) * s : b - (h + p.pad) * s),
    scale: s, opacity: 1, lift: 0,
  };
};

/** The box zoomed by k around a fixed point, still on whole pixels. */
const zoom = (b: Box, k: number, ax: number, ay: number): Box => ({
  ...b, x: Math.round(ax + (b.x - ax) * k), y: Math.round(ay + (b.y - ay) * k), scale: b.scale * k,
});

const between = (a: Box, b: Box, k: number): Box => ({
  ...a, x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, scale: a.scale + (b.scale - a.scale) * k,
});

const moved = (b: Box, dx: number, dy: number): Box => ({...b, x: b.x + dx, y: b.y + dy});

/** Grid cells for the Collection finale: two columns, a lone last one is centred. */
export const gridCell = (i: number, n: number): Area => {
  const rows = Math.ceil(n / 2);
  const h = (1560 - 372 - (rows - 1) * 22) / rows;
  const left = i === n - 1 && n % 2 ? 307 : i % 2 ? 551 : 64;
  const top = 372 + Math.floor(i / 2) * (h + 22);
  return [left, top, left + 465, top + h];
};
export const GRID_LABEL = 112;                                            // name and price under each product

const hookBox = (f: number, props: Props): Box | null => {
  const t = hookTimes(props);
  if (f < t.whip || f >= t.end + 10) return null;
  const hang = props.style.surface === 'wall';
  const [, , , floor] = HOOK_AREA;
  const a = fit(props.products[0], HOOK_AREA, hang, MAX_UPSCALE / PUSH);
  const b = zoom(a, 1.05, 540, floor);
  const c = zoom(a, PUSH, 540, floor);
  let box = a;
  if (f < t.settled) box = moved(a, Math.round(1150 * (1 - settle(f, t.whip, t.settled - t.whip, 15))), 0);
  else if (f >= t.name && f < t.push) box = f >= 136 ? b : between(a, b, smooth(ramp(f, t.name, 136)));
  else if (f >= t.push) box = f >= t.pushed ? c : between(b, c, smooth(ramp(f, t.push, t.pushed)));
  return moved(box, ...shake(f, t.price));
};

const offerBox = (f: number, props: Props): Box | null => {
  const t = offerTimes(props);
  if (f < t.drop || f >= t.end + 10) return null;
  const a = fit(props.products[0], OFFER_AREA, props.style.surface === 'wall');
  // Falls faster and faster, then two bounces, then perfectly still.
  let lift = 0;
  if (f < t.land) lift = 1500 * (1 - ramp(f, t.drop, t.land) ** 2);
  else if (f < t.land + 13) lift = 96 * 4 * ramp(f, t.land, t.land + 13) * (1 - ramp(f, t.land, t.land + 13));
  else if (f < t.settled) lift = 26 * 4 * ramp(f, t.land + 13, t.settled) * (1 - ramp(f, t.land + 13, t.settled));
  lift = Math.round(lift);
  const [sx, sy] = shake(f, t.stamp);
  return {...moved(a, sx, sy - lift), lift};
};

/** Even products slide in from the right (the last one slides out left); odd ones are hard cuts. */
export const SLIDE = 9;
export const slides = (i: number) => i % 2 === 1;

const collectionBox = (f: number, props: Props, i: number): Box | null => {
  const t = collectionTimes(props);
  const p = props.products[i];
  const n = props.products.length;
  const hang = props.style.surface === 'wall';
  if (f >= t.finale) {                                                    // everyone in the grid
    if (f >= t.end + 10) return null;
    const [l, top, r, b] = gridCell(i, n);
    const a = fit(p, [l + 24, top + 20, r - 24, b - GRID_LABEL - 14], hang);
    const k = settle(f, t.finale + 2 + i * 3, 16, 14);
    return k === 0 ? null : k === 1 ? a : {...moved(a, 0, Math.round(-260 * (1 - k))), opacity: Math.min(k * 2, 1)};
  }
  const a = fit(p, SHOW_AREA, hang);
  const [from, to] = [t.cuts[i], t.cuts[i + 1]];
  if (f < from) return null;
  if (f >= to) {                                                          // pushed out by the next slide
    if (!(i + 1 < n && slides(i + 1) && f < to + SLIDE)) return null;
    return moved(a, Math.round(-1080 * settle(f, to, SLIDE, 20)), 0);
  }
  if (slides(i)) return moved(a, Math.round(1080 * (1 - settle(f, from, SLIDE, 20))), 0);
  const punch = 1 + 0.12 * (1 - settle(f, from - 1, 9, 16));              // hard cut: lands slightly big
  return punch === 1 ? a : zoom(a, punch, 540, SHOW_AREA[3]);
};

// ---- Cinematic ----
export const WINDOW: Area = [0, 0, 1080, 1230];                          // close-ups fill this; words stay below it
const TALL = 866;                                                         // 45% of the screen's height at the start

type Camera = {zoom: number; pan: number};
/** The camera: how close it is and how far it has slid. The scene follows it by depth, the product as one piece. */
const leg = (f: number): [Camera, Camera, number] => {
  const t = cinemaTimes;
  const [start, near, dive, away, wide, last] = [
    {zoom: 1, pan: -18}, {zoom: 1.03, pan: 0}, {zoom: 1.5, pan: 26}, {zoom: 1.32, pan: -30}, {zoom: 1, pan: 0}, {zoom: 1.05, pan: 0}];
  if (f < t.go) return [start, near, easeOut(ramp(f, 0, t.arrive))];
  if (f < (t.in1Done + t.back) / 2) return [near, dive, easeIn(ramp(f, t.go, t.in1Done))];
  if (f < t.drift) return [away, wide, easeOut(ramp(f, t.back, t.settled))];
  return [wide, last, smooth(ramp(f, t.drift, t.total))];
};
export const camera = (f: number): Camera => {
  const [a, b, p] = leg(f);
  return {zoom: a.zoom + (b.zoom - a.zoom) * p, pan: a.pan + (b.pan - a.pan) * p};
};

/** The whole product standing in the scene. */
export const heroBox = (f: number, props: Props): Box => {
  const base = props.scene!.baseY;
  const rest = fit(props.products[0], [90, base - TALL, 990, base], false, MAX_UPSCALE / 1.05);
  const at = (c: Camera) => moved(zoom(rest, c.zoom, 540, base), c.pan, 0);
  const [a, b, p] = leg(f);
  return p === 0 ? at(a) : p === 1 ? at(b) : between(at(a), at(b), p);
};

/** Close-up number i: the product at one fixed, larger scale, sliding slowly behind the window. */
export const closeUpBox = (f: number, props: Props, i: number): Box => {
  const t = cinemaTimes;
  const c = props.closeUps![i];
  const [from, still, leave, gone] = i === 0 ? [t.in1, t.still1, t.sweep1, t.in2Done] : [t.in2, t.still2, t.sweep2, t.backDone];
  const slide = f < still ? 54 * (1 - easeOut(ramp(f, from, still))) : -46 * easeIn(ramp(f, leave, gone));
  const rise = i === 0 ? 0.55 : -0.55;
  return {
    x: Math.round((WINDOW[0] + WINDOW[2]) / 2 - c.x * c.zoom) + slide,
    y: Math.round((WINDOW[1] + WINDOW[3]) / 2 - c.y * c.zoom) + slide * rise,
    scale: c.zoom, opacity: 1, lift: 0,
  };
};

const cinemaBox = (f: number, props: Props): Box | null => {
  const t = cinemaTimes;
  if (f >= t.endDone) return null;
  if (f < t.in1Done || f >= t.back) return heroBox(f, props);
  return closeUpBox(f, props, f < t.in2Done ? 0 : 1);
};

/** For the tests: every part of the screen that shows product on this frame. */
export const productAreas = (f: number, props: Props, template: Template): Area[] => {
  const area = (b: Box, p: Product): Area => {
    const m = p.pad * b.scale;
    return [b.x + m, b.y + m, b.x + p.w * b.scale - m, b.y + p.h * b.scale - m];
  };
  if (template !== 'Cinematic') {
    return props.products.flatMap((p, i) => {
      const b = productBox(f, props, template, i);
      return b ? [area(b, p)] : [];
    });
  }
  const t = cinemaTimes;
  const p = props.products[0];
  const clip = ([l, a, r, b]: Area): Area => [Math.max(l, WINDOW[0]), Math.max(a, WINDOW[1]), Math.min(r, WINDOW[2]), Math.min(b, WINDOW[3])];
  return [
    ...(f < t.in1Done || (f >= t.back && f < t.endDone) ? [area(heroBox(f, props), p)] : []),
    ...(f >= t.in1 && f < t.in2Done ? [clip(area(closeUpBox(f, props, 0), p))] : []),
    ...(f >= t.in2 && f < t.backDone ? [clip(area(closeUpBox(f, props, 1), p))] : []),
  ];
};

/** Where product number `index` is on this frame, or null when it is not on screen. */
export const productBox = (frame: number, props: Props, template: Template, index = 0): Box | null => {
  if (template !== 'Collection' && index > 0) return null;               // these show one product
  if (template === 'Cinematic') return cinemaBox(frame, props);
  if (template === 'HookReveal') return hookBox(frame, props);
  if (template === 'OfferBlast') return offerBox(frame, props);
  return collectionBox(frame, props, index);
};

/** Where the product rests, for its shadow and the surface under it. */
export const restingBox = (box: Box): Box => ({...box, y: box.y + box.lift, lift: 0});

/** Name of a scale in Product.sharp. */
export const sharpKey = (scale: number) => scale.toFixed(6);
