// When everything happens, in frames (30 a second). Used by the templates and by boxes.mjs.
import {spring} from 'remotion';
import type {Props} from './types';

export const FPS = 30;
const sec = (s: number) => Math.round(s * FPS);

/** The music beat closest to `want`, if one lies between lo and hi. Otherwise `want`. */
export const onBeat = (beats: number[], want: number, lo: number, hi: number) => {
  const ok = beats.map(sec).filter((b) => b >= lo && b <= hi);
  return ok.length ? ok.reduce((a, b) => (Math.abs(b - want) < Math.abs(a - want) ? b : a)) : want;
};

/** Spring from exactly 0 (before `at`) to exactly 1 (from at + length on). */
export const settle = (frame: number, at: number, length: number, damping = 13, stiffness = 170) => {
  if (frame <= at) return 0;
  if (frame >= at + length) return 1;
  return spring({frame: frame - at, fps: FPS, durationInFrames: length, config: {damping, stiffness, mass: 0.7}});
};

/** 0..1 at an even speed. */
export const ramp = (frame: number, from: number, to: number) => Math.min(Math.max((frame - from) / (to - from), 0), 1);
export const smooth = (p: number) => p * p * (3 - 2 * p);

/** Screen shake: 10 frames, whole pixels, dies away to exactly nothing. */
export const shake = (frame: number, at: number, size = 16): [number, number] => {
  const p = frame - at;
  if (p < 0 || p >= 10) return [0, 0];
  const k = size * (1 - p / 10) ** 2;
  return [Math.round(k * Math.cos(p * 2.4)), Math.round(k * Math.sin(p * 3.1 + 1))];
};

export const hookTimes = (p: Props) => ({
  whip: 18, settled: 30, hold1: 36, sweep: 48, name: 72,
  price: onBeat(p.beats, 96, 84, 114),
  sticker: 118, hold2: 150, push: 180, pushed: 198, hold3: 204, end: 222, total: 270,
});

export const offerTimes = (p: Props) => ({
  drop: 21, land: 33, settled: 54, hold1: 66, old: 72, strike: 84,
  price: onBeat(p.beats, 106, 98, 114),
  stamp: 126, burst: 128, clear: 178, hold2: 186, end: 198, total: 240,
});

/** Cinematic: fixed times, no beats. Every hold has at least 3 still frames on each side. */
export const cinemaTimes = {
  arrive: 15, hold1: 18, go: 21, hookOut: 29, in1: 34, in1Done: 44,
  still1: 54, hold2: 58, sweep1: 62, in2: 80, in2Done: 90,
  pushStill: 92, pushHold: 98, pushOn: 104,             // when the photo is too soft for close-ups
  still2: 100, hold3: 104, sweep2: 108, back: 124, backDone: 136,
  settled: 159, hold4: 165, drift: 171, cardOut: 200, end: 202, endDone: 216, dim: 287, total: 300,
};
export const easeOut = (p: number) => 1 - (1 - p) ** 3;
export const easeIn = (p: number) => p ** 3;

/** Title, then one product per cut (0.9 to 1.3 seconds, on a beat if there is music), grid, end card. */
export const collectionTimes = (p: Props) => {
  const cuts = [onBeat(p.beats, 24, 20, 30)];
  for (const _ of p.products) {
    const last = cuts[cuts.length - 1];
    cuts.push(onBeat(p.beats, last + 36, last + 27, last + 39));
  }
  const finale = cuts[cuts.length - 1];
  const end = Math.max(finale + 84, 300 - 75);         // the whole reel is never under 10 seconds
  return {cuts, finale, gridHold: finale + 48, end, total: end + 75};
};
