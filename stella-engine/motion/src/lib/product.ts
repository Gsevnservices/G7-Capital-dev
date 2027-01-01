// THE PRODUCT RULE. The product may only be moved, resized evenly and faded. This file is the only
// place that decides where it is. The templates draw it here, and the fidelity check looks for it here.
import {cinemaTimes, collectionTimes, easeIn, easeOut, hookTimes, offerTimes, ramp, settle, shake, smooth} from './timing';
import type {Item, Product, Props, Template} from './types';

export type Box = {x: number; y: number; scale: number; opacity: number; lift: number};
export type Area = [number, number, number, number];                     // left, top, right, bottom
export type Hold = {frame: number; products: number[]; window?: Area; label?: string};   // which products to check when; window = a close-up's area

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

// Size on screen by the item's shape. Words end at 524, and the branding strip starts at 1458, so an item can
// never be taller than 866: a "tall" item reaches 45%, not its full 52%, because text may never touch it.
const SIZE = {tall: {height: 0.52 * 1920}, square: {height: 0.4 * 1920}, wide: {width: 0.78 * 1080}, flat: {width: 0.82 * 1080}};
const MAX_TALL = 866;
const OPEN = 1.03;                                                       // the opening shot is this much closer than the rest
const MAX_WIDE = 0.86 * 1080;
const LOWEST_BASE = 1420;
export const HOOK_Y = 554;                                               // every hanger hangs from this height...
const OFF_FLOOR = 44;                                                    // ...and the garment stays at least this far above the floor

export type Rest = {
  scale: number; baseY: number; width: number; height: number; limited_by: string;
  ground: number;                                                        // cut-out row that lies on the floor. A hanging garment ends above it
  open: number;                                                          // how much closer the camera is in the opening shot
};
/** Size and standing place at rest. Low items stand a little higher, so the picture stays balanced. */
export const restPlace = (p: {w: number; h: number; pad: number; item: Item}): Rest => {
  const w = p.w - 2 * p.pad;
  const h = p.item.base_y - p.pad;                                        // down to the base line
  const want = SIZE[p.item.shape];
  const target = 'height' in want ? want.height / h : want.width / w;
  const limits: [string, number][] = [
    ['the size rule', target], ['room between the words', (p.item.hook ? LOWEST_BASE - OFF_FLOOR - HOOK_Y : MAX_TALL) / h], ['screen width', MAX_WIDE / w],
    ['photo sharpness', p.item.usable_zoom], ['the 2x limit', MAX_UPSCALE / 1.05]];
  const [limited_by, scale] = limits.reduce((x, y) => (y[1] < x[1] ? y : x));
  // A wide item leaves much of the screen empty, so its opening shot starts closer: up to 86% of the width.
  const closer = p.item.shape === 'wide' ? Math.min(MAX_WIDE / w, MAX_TALL / h, p.item.usable_zoom, MAX_UPSCALE) / scale : 0;
  return {
    scale, width: w * scale, height: h * scale, limited_by, open: Math.max(OPEN, closer),
    baseY: p.item.hook ? LOWEST_BASE : Math.round(LOWEST_BASE - 0.28 * (MAX_TALL - h * scale)),
    ground: p.item.hook ? p.item.hook.y + (LOWEST_BASE - HOOK_Y) / scale : p.item.base_y,
  };
};

const rest = ({products: [p], item}: Props): Rest => restPlace({w: p.w, h: p.h, pad: p.pad, item: item!});

type Camera = {zoom: number; pan: number};
/** The camera: how close it is and how far it has slid. The scene follows it by depth, the product as one piece. */
const leg = (f: number, open: number): [Camera, Camera, number] => {
  const t = cinemaTimes;
  const [start, near, dive, away, wide, last] = [
    {zoom: open / OPEN, pan: -18}, {zoom: open, pan: 0}, {zoom: 1.5, pan: 26}, {zoom: 1.32, pan: -30}, {zoom: 1, pan: 0}, {zoom: 1.05, pan: 0}];
  if (f < t.go) return [start, near, easeOut(ramp(f, 0, t.arrive))];
  if (f < (t.in1Done + t.back) / 2) return [near, dive, easeIn(ramp(f, t.go, t.in1Done))];
  if (f < t.drift) return [away, wide, easeOut(ramp(f, t.back, t.settled))];
  return [wide, last, smooth(ramp(f, t.drift, t.total))];
};
export const camera = (f: number, props: Props): Camera => {
  const [a, b, p] = leg(f, rest(props).open);
  return {zoom: a.zoom + (b.zoom - a.zoom) * p, pan: a.pan + (b.pan - a.pan) * p};
};

/** The whole product standing in the scene. Its base line is always exactly on baseY. */
export const heroBox = (f: number, props: Props): Box => {
  const p = props.products[0];
  const base = props.scene!.baseY;
  const {scale, ground, open} = rest(props);
  const at = (c: Camera): Box => {
    const s = scale * c.zoom;
    const x = 540 - (p.w / 2) * s;
    return {x: (c.pan ? x : Math.round(x)) + c.pan, y: Math.round(base - ground * s), scale: s, opacity: 1, lift: 0};
  };
  const [a, b, k] = leg(f, open);
  return k === 0 ? at(a) : k === 1 ? at(b) : between(at(a), at(b), k);
};

// Push-in: used instead of the two close-ups when the photo is too soft to enlarge. The same scene and the
// same standing product, moved up so that the item fills the close-up window. Nothing is cut off.
const PUSH_FLOOR = 1130;
export const pushShift = (props: Props) => props.scene!.baseY - PUSH_FLOOR;
export const pushCamera = (f: number, props: Props): Camera => {
  const t = cinemaTimes;
  const r = rest(props);
  const near = Math.min(990 / r.width, (PUSH_FLOOR - 70) / ((r.ground - props.products[0].pad) * r.scale), props.item!.usable_zoom / r.scale);
  if (f <= t.pushOn) return {zoom: near * (0.84 + 0.16 * easeOut(ramp(f, t.in1, t.pushStill))), pan: 0};
  return {zoom: near * (1 + 0.025 * easeIn(ramp(f, t.pushOn, t.backDone))), pan: 0};
};
export const pushBox = (f: number, props: Props): Box => {
  const p = props.products[0];
  const {scale, ground} = rest(props);
  const s = scale * pushCamera(f, props).zoom;
  const still = f >= cinemaTimes.pushStill && f <= cinemaTimes.pushOn;
  const [x, y] = [540 - (p.w / 2) * s, PUSH_FLOOR - ground * s];
  return {x: still ? Math.round(x) : x, y: still ? Math.round(y) : y, scale: s, opacity: 1, lift: 0};
};

/** How far the item's base is from the set's surface, in pixels, on every frame that shows the whole item. For a
 *  garment on a hanger: how far its hook is from the point it hangs from.
 *  The surface point is moved by the camera like the picture is. An item must never float. */
export const groundGaps = (props: Props): {frame: number; gap: number}[] => {
  const t = cinemaTimes;
  const {baseY, surfaceY} = props.scene!;
  const {hook, base_y} = props.item!;
  const [row, held] = hook ? [hook.y, HOOK_Y - baseY + surfaceY] : [base_y, surfaceY];
  const gap = (frame: number, b: Box, zoom: number, shift: number) => ({frame, gap: Math.abs(b.y + row * b.scale - (baseY + (held - baseY) * zoom - shift))});
  return Array.from({length: t.endDone}, (_, f) => [
    ...(f < t.in1Done || f >= t.back ? [gap(f, heroBox(f, props), camera(f, props).zoom, 0)] : []),
    ...(!props.closeUps!.length && f >= t.in1 && f < t.backDone ? [gap(f, pushBox(f, props), pushCamera(f, props).zoom, pushShift(props))] : []),
  ]).flat();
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
  if (!props.closeUps!.length) return pushBox(f, props);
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
    ...(!props.closeUps!.length && f >= t.in1 && f < t.backDone ? [clip(area(pushBox(f, props), p))] : []),
    ...(props.closeUps!.length && f >= t.in1 && f < t.in2Done ? [clip(area(closeUpBox(f, props, 0), p))] : []),
    ...(props.closeUps!.length && f >= t.in2 && f < t.backDone ? [clip(area(closeUpBox(f, props, 1), p))] : []),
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
