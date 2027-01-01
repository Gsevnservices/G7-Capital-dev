// Text that always fits its area, plus the kinetic pieces: typing, slamming, stickers.
import {useMemo, type CSSProperties, type FC, type ReactNode} from 'react';
import {inkOn} from './colour';
import {FONT} from './ready';
import {ramp, settle} from './timing';

const LINE = 1.32;                              // line height; tall enough for Hindi vowel signs
let pen: CanvasRenderingContext2D | null = null;
export const textWidth = (text: string, size: number, weight = 700, font = FONT) => {
  pen ??= document.createElement('canvas').getContext('2d')!;
  pen.font = `${weight} 100px ${font}`;
  return (pen.measureText(text).width * size) / 100;
};

const wrap = (text: string, size: number, maxW: number, weight: number, font: string) => {
  const lines: string[] = [];
  for (const word of text.split(/\s+/)) {
    const joined = lines.length ? `${lines[lines.length - 1]} ${word}` : word;
    if (lines.length && textWidth(joined, size, weight, font) <= maxW) lines[lines.length - 1] = joined;
    else lines.push(word);
  }
  return lines;
};

export type Fitted = {lines: string[]; size: number; height: number};
/** Biggest size at which the text fits in the width with at most `rows` lines. Too long: ends with "…". */
export const fitText = (text: string, maxW: number, maxSize: number, rows = 1, weight = 700, minSize = 30, font = FONT): Fitted => {
  for (let size = maxSize; size >= minSize; size -= 2) {
    const lines = wrap(text, size, maxW, weight, font);
    if (lines.length <= rows && lines.every((l) => textWidth(l, size, weight, font) <= maxW)) {
      return {lines, size, height: lines.length * size * LINE};
    }
  }
  const lines = wrap(text, minSize, maxW, weight, font).slice(0, rows);
  let last = [...lines[lines.length - 1]];
  while (last.length > 1 && textWidth(last.join('') + '…', minSize, weight, font) > maxW) last = last.slice(0, -1);
  lines[lines.length - 1] = last.join('').trimEnd() + '…';
  return {lines, size: minSize, height: lines.length * minSize * LINE};
};
export const useFit = (...a: Parameters<typeof fitText>) => useMemo(() => fitText(...a), a);

/** One line of text. `tag` lets the tests find it. */
export const Line: FC<{tag: string; size: number; weight?: number; style?: CSSProperties; children: ReactNode}> = (
  {tag, size, weight = 700, style, children},
) => (
  <div data-t={tag} style={{fontFamily: FONT, fontWeight: weight, fontSize: size, lineHeight: LINE, whiteSpace: 'pre', width: 'max-content', ...style}}>
    {children}
  </div>
);

/** Lines of text, each on its own colour block, centred on y. */
const Blocks: FC<{fit: Fitted; tag: string; colour: string; y: number; style: CSSProperties; kick?: (i: number) => number}> = ({fit, tag, colour, y, style, kick}) => (
  <div style={{position: 'absolute', left: 0, width: 1080, top: y - (fit.height + fit.lines.length * 22 - 12) / 2, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, ...style}}>
    {fit.lines.map((l, i) => (
      <Line key={i} tag={`${tag}${i}`} size={fit.size} style={{background: colour, color: inkOn(colour), padding: '6px 30px', borderRadius: 14, transform: `scale(${1 + (kick?.(i) ?? 0)}) rotate(${i % 2 ? 0.8 : -0.8}deg)`}}>{l}</Line>
    ))}
  </div>
);

/** The hook. Giant and complete at frame 0, each line kicks in turn. At `shrink` it flies up and a
 *  readable headline version takes over, until `leave`. */
export const Hook: FC<{frame: number; text: string; colour: string; shrink?: number; leave?: number}> = ({frame, text, colour, shrink = 9999, leave = 9999}) => {
  const big = useFit(text, 880, 170, 4);
  const small = useFit(text, 880, 78, 2);
  const out = ramp(frame, shrink, shrink + 9);
  const k = settle(frame, shrink + 5, 12, 13);
  const gone = ramp(frame, leave, leave + 7);
  return (
    <>
      {out < 1 ? <Blocks fit={big} tag="hook" colour={colour} y={910} kick={(i) => Math.max(0, 1 - Math.abs(frame - 3 - i * 4) / 4) * 0.07}
        style={{transform: `translateY(${-560 * out * out}px) scale(${1 - 0.7 * out})`, opacity: 1 - out ** 3}} /> : null}
      {k > 0 && gone < 1 ? <Blocks fit={small} tag="hook-small" colour={colour} y={378}
        style={{transform: `translateX(${-1100 * gone * gone}px) scale(${0.4 + 0.6 * k})`, opacity: Math.min(k * 2, 1)}} /> : null}
    </>
  );
};

const letters = (s: string) => [...new Intl.Segmenter('hi', {granularity: 'grapheme'}).segment(s)].map((g) => g.segment);
/** Types text one letter at a time. The rest is there but see-through, so nothing jumps. */
export const Typed: FC<{frame: number; at: number; text: string}> = ({frame, at, text}) => {
  const all = letters(text);
  const n = Math.max(0, Math.min(all.length, Math.ceil((frame - at) * Math.max(all.length / 20, 0.9))));
  return <>{all.slice(0, n).join('')}<span style={{opacity: 0}}>{all.slice(n).join('')}</span></>;
};

/** Slams in from very large to its real size in 5 frames. */
export const slam = (frame: number, at: number): CSSProperties => {
  const p = ramp(frame, at - 5, at);
  const squash = frame > at ? 1 - 0.06 * Math.max(0, 1 - (frame - at) / 5) : 1;
  return {opacity: Math.min(p * 1.6, 1), transform: `scale(${(1 + 2.2 * (1 - p) ** 2) * squash})`};
};

// Outline of each sticker shape, as points around a circle of radius 1.
const shapes = {
  scallop: (a: number) => 0.93 + 0.07 * Math.abs(Math.cos(a * 8)),
  burst: (a: number) => 0.9 + 0.1 * (2 * Math.abs(((a * 16) / (2 * Math.PI)) % 1 - 0.5) * 2 - 1),
  seal: (a: number) => 0.965 + 0.035 * Math.cos(a * 20),
};
export const Sticker: FC<{kind: 'scallop' | 'tag' | 'burst' | 'seal'; colour: string; text: string; size: number; tag?: string}> = (
  {kind, colour, text, size, tag = 'sticker'},
) => {
  const ink = inkOn(colour);
  const fit = useFit(text, size * 0.66, size * 0.34, 2);
  const path = useMemo(() => {
    if (kind === 'tag') return 'M-0.62,-0.96 L0.62,-0.96 L0.88,-0.62 L0.88,0.96 L-0.88,0.96 L-0.88,-0.62 Z';
    const pts = Array.from({length: 256}, (_, i) => {
      const a = (i / 256) * 2 * Math.PI;
      const r = shapes[kind](a);
      return `${(r * Math.cos(a)).toFixed(4)},${(r * Math.sin(a)).toFixed(4)}`;
    });
    return `M${pts.join('L')}Z`;
  }, [kind]);
  return (
    <div style={{width: size, height: size, position: 'relative', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
      <svg viewBox="-1 -1 2 2" width={size} height={size} style={{position: 'absolute', inset: 0}}>
        <path d={path} fill={colour} />
        {kind === 'tag'
          ? <circle cx={0} cy={-0.76} r={0.08} fill={ink} opacity={0.75} />
          : <circle r={0.82} fill="none" stroke={ink} strokeWidth={0.018} strokeDasharray="0.05 0.035" opacity={0.75} />}
      </svg>
      {fit.lines.map((l, i) => <Line key={i} tag={`${tag}${i}`} size={fit.size} style={{position: 'relative', color: ink, lineHeight: 1.12}}>{l}</Line>)}
    </div>
  );
};
