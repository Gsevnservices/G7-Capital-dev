// Everything around the product: moving backdrop, surface, shadow, streaks, light sweep, confetti.
import {useLayoutEffect, useRef, type CSSProperties, type FC, type ReactNode} from 'react';
import {AbsoluteFill, Html5Audio, Img, interpolate, random, staticFile} from 'remotion';
import {fade, inkOn, mix} from './colour';
import {restingBox, sharpKey, type Box} from './product';
import {usePicture} from './ready';
import {Line, useFit} from './text';
import {FPS, ramp, settle} from './timing';
import type {Product, Props} from './types';

const W = 1080;
const H = 1920;

/** Category pattern, always slowly moving. Drawn as one SVG so it stays sharp and cheap. */
export const Pattern: FC<{kind: Props['style']['pattern']; colour: string; frame: number; strength?: number; cy?: number}> = (
  {kind, colour, frame, strength = 0.16, cy = 880},
) => {
  let marks: ReactNode;
  if (kind === 'rays') {
    marks = Array.from({length: 14}, (_, i) => {
      const a = (i / 14) * 2 * Math.PI + frame * 0.006;
      const p = (d: number) => `${540 + 1700 * Math.cos(a + d)},${cy + 1700 * Math.sin(a + d)}`;
      return <polygon key={i} points={`540,${cy} ${p(-0.112)} ${p(0.112)}`} fill={colour} opacity={strength} />;
    });
  } else if (kind === 'rings') {
    marks = Array.from({length: 9}, (_, i) => {
      const r = ((i * 150 + frame * 2.2) % 1350) + 60;
      return <circle key={i} cx={540} cy={cy} r={r} fill="none" stroke={colour} strokeWidth={34} opacity={strength * Math.min(1, (1410 - r) / 300)} />;
    });
  } else if (kind === 'stripes') {
    marks = Array.from({length: 22}, (_, i) => {
      const x = i * 170 - 1400 + ((frame * 2.4) % 170);
      return <polygon key={i} points={`${x},1960 ${x + 62},1960 ${x + 1062},-40 ${x + 1000},-40`} fill={colour} opacity={strength} />;
    });
  } else {
    marks = Array.from({length: 18}, (_, i) => {
      const y = (random(`y${i}`) * 2100 - frame * (1 + 2 * random(`v${i}`)) + 4200) % 2100 - 90;
      return <circle key={i} cx={random(`x${i}`) * W + 26 * Math.sin(frame / 26 + i)} cy={y} r={26 + 74 * random(`r${i}`)} fill={colour} opacity={strength * (0.5 + 0.7 * random(`o${i}`))} />;
    });
  }
  return <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} style={{position: 'absolute', inset: 0}}>{marks}</svg>;
};

/** Soft two-colour backdrop with a glow behind the product and the category pattern. */
export const Backdrop: FC<{top: string; bottom: string; glow: string; kind: Props['style']['pattern']; frame: number; strength?: number; tint?: string}> = (
  {top, bottom, glow, kind, frame, strength, tint},
) => (
  <AbsoluteFill style={{inset: -40, width: W + 80, height: H + 80, background: `linear-gradient(${top}, ${bottom})`}}>
    <div style={{position: 'absolute', left: 40, top: 40, width: W, height: H}}>
      <Pattern kind={kind} colour={tint ?? glow} frame={frame} strength={strength} />
    </div>
    <AbsoluteFill style={{background: `radial-gradient(ellipse 60% 42% at 50% 47%, ${fade(glow, 0.75)}, ${fade(glow, 0)})`}} />
  </AbsoluteFill>
);

const ground = (p: Product, b: Box) => {
  const r = restingBox(b);
  return {x: r.x + ((p.base[0] + p.base[1]) / 2) * r.scale, y: r.y + (p.h - p.pad) * r.scale, w: (p.base[1] - p.base[0]) * r.scale};
};

/** The stand or table under the product. Follows the product's size and place, not its bounce. */
export const Surface: FC<{props: Props; box: Box; arrive?: number}> = ({props, box, arrive = 1}) => {
  const {surface, surfaceTop: top, surfaceSide: side} = props.style;
  const p = props.products[0];
  const g = ground(p, box);
  const down = (1 - arrive) * 800;
  if (surface === 'wall') return null;
  if (surface === 'table') {
    return <div style={{position: 'absolute', left: -60, width: W + 120, top: g.y - 110 + down, height: H, background: `linear-gradient(${top}, ${side} 60%)`, boxShadow: `0 -3px 0 ${mix(top, '#ffffff', 0.35)}`}} />;
  }
  const rx = Math.min(Math.max((p.w * box.scale) / 2, g.w * 0.75) + 60, 520);
  const ry = rx * 0.13;
  const cy = g.y - ry * 0.25 + down;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
      <defs><linearGradient id="side"><stop offset="0" stopColor={mix(side, '#000000', 0.12)} /><stop offset="0.35" stopColor={mix(side, '#ffffff', 0.18)} /><stop offset="1" stopColor={mix(side, '#000000', 0.2)} /></linearGradient></defs>
      <path d={`M${g.x - rx},${cy} A${rx},${ry} 0 0 0 ${g.x + rx},${cy} V${H + 60} H${g.x - rx} Z`} fill="url(#side)" />
      <ellipse cx={g.x} cy={cy} rx={rx} ry={ry} fill={top} />
    </svg>
  );
};

/** Shadow behind and under the product. It shrinks and fades while the product is in the air. */
export const Shadow: FC<{props: Props; product: Product; box: Box; strength?: number}> = ({props, product: p, box, strength = 1}) => {
  const g = ground(p, box);
  const size = p.h * box.scale;
  const near = 1 / (1 + box.lift / 160);
  const m = p.shadowMargin;
  const hang = props.style.surface === 'wall';
  const off = (hang ? 0.03 : 0.018) * size;
  const oval = (w: number, h: number, k: number) => (
    <div style={{position: 'absolute', left: g.x - (w * near) / 2, top: g.y - h / 2, width: w * near, height: h, borderRadius: '50%', opacity: k * near * box.opacity * strength, background: `radial-gradient(closest-side, ${props.style.shadow}, ${fade(props.style.shadow, 0.55)} 55%, ${fade(props.style.shadow, 0)})`}} />
  );
  return (
    <>
      <Img src={staticFile(p.shadow)} style={{position: 'absolute', left: 0, top: 0, width: p.w + 2 * m, height: p.h + 2 * m, transformOrigin: '0 0', opacity: (hang ? 0.4 : 0.22) * near * box.opacity * strength, transform: `translate(${box.x - m * box.scale + off}px, ${box.y - m * box.scale + off}px) scale(${box.scale})`}} />
      {hang ? null : <>{oval(g.w * 1.3, Math.max(g.w * 0.12, 14), 0.55)}{oval(g.w * 1.06, Math.max(g.w * 0.045, 8), 0.8)}</>}
    </>
  );
};

/** THE PRODUCT: its own pixels, only moved, evenly resized and faded. At rest it uses the copy that
 *  Python already resized to exactly this scale, so the browser does not have to resize anything. */
export const ProductImage: FC<{product: Product; box: Box}> = ({product: p, box}) => {
  const sharp = p.sharp[sharpKey(box.scale)];
  return (
    <Img
      src={staticFile(sharp ?? p.src)}
      style={{position: 'absolute', left: 0, top: 0, maxWidth: 'none', transformOrigin: '0 0', opacity: box.opacity,
        ...(sharp ? {} : {width: p.w, height: p.h}),
        transform: `translate(${box.x}px, ${box.y}px)${sharp ? '' : ` scale(${box.scale})`}`}}
    />
  );
};

/** A bright band that crosses the product once. Only used outside hold frames. */
export const Sweep: FC<{product: Product; box: Box; progress: number; strength?: number}> = ({product: p, box, progress, strength = 0.62}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const im = usePicture(p.src);
  const w = Math.ceil(p.w * box.scale);
  const h = Math.ceil(p.h * box.scale);
  useLayoutEffect(() => {
    const c = ref.current?.getContext('2d');
    if (!c) return;
    c.globalCompositeOperation = 'source-over';
    c.clearRect(0, 0, w, h);
    if (progress <= 0 || progress >= 1) return;
    c.drawImage(im, 0, 0, w, h);                             // the product's outline only...
    c.globalCompositeOperation = 'source-in';                // ...every pixel is replaced by the light
    const x = -0.6 * w + progress * 2.2 * w;
    const g = c.createLinearGradient(x - 0.24 * w, 0, x + 0.24 * w, 0.24 * w);
    g.addColorStop(0, 'rgba(255,255,255,0)');
    g.addColorStop(0.5, `rgba(255,255,255,${strength})`);
    g.addColorStop(1, 'rgba(255,255,255,0)');
    c.fillStyle = g;
    c.fillRect(0, 0, w, h);
  }, [im, w, h, progress, strength]);
  if (progress <= 0 || progress >= 1) return null;
  return <canvas ref={ref} width={w} height={h} style={{position: 'absolute', left: box.x, top: box.y}} />;
};

/** Speed lines behind a product that whips in from the right. */
export const Streaks: FC<{frame: number; at: number; colours: string[]}> = ({frame, at, colours}) => {
  const p = ramp(frame, at - 2, at + 14);
  if (p === 0 || p === 1) return null;
  return (
    <>
      {Array.from({length: 16}, (_, i) => {
        const len = 420 + 520 * random(`l${i}`);
        const x = interpolate(p, [0, 1], [1150 + 300 * random(`x${i}`), -len - 200]);
        return <div key={i} style={{position: 'absolute', top: 560 + 660 * random(`y${i}`), left: x, width: len, height: 6 + 18 * random(`h${i}`), borderRadius: 20, opacity: 0.85 * (1 - p * p), background: `linear-gradient(90deg, ${colours[i % colours.length]}, ${fade(colours[i % colours.length], 0)})`}} />;
      })}
    </>
  );
};

/** Ring of dust where the product lands. */
export const Puff: FC<{frame: number; at: number; x: number; y: number; colour: string}> = ({frame, at, x, y, colour}) => {
  const p = ramp(frame, at, at + 14);
  if (p === 0 || p === 1) return null;
  return (
    <>
      {Array.from({length: 14}, (_, i) => {
        const side = i % 2 ? 1 : -1;
        const r = (16 + 26 * random(`r${i}`)) * (1 - p * 0.5);
        const d = (180 + 330 * random(`d${i}`)) * (1 - (1 - p) ** 2);
        return <div key={i} style={{position: 'absolute', left: x + side * d - r, top: y - r - 60 * p * random(`u${i}`), width: 2 * r, height: 2 * r, borderRadius: '50%', background: colour, opacity: 0.7 * (1 - p)}} />;
      })}
    </>
  );
};

const Diya: FC<{size: number; frame: number; seed: number}> = ({size, frame, seed}) => (
  <svg width={size} height={size} viewBox="0 0 100 100">
    <path d={`M50,${6 + 5 * Math.sin(frame / 2 + seed)} C70,34 62,54 50,56 C38,54 30,34 50,6 Z`} fill="#FFC542" />
    <path d="M50,26 C58,40 55,50 50,52 C45,50 42,40 50,26 Z" fill="#FFF3C4" />
    <path d="M6,56 C26,64 74,64 94,56 C88,86 68,94 50,94 C32,94 12,86 6,56 Z" fill="#B4532A" />
    <path d="M6,56 C26,66 74,66 94,56 C74,52 26,52 6,56 Z" fill="#E08A4B" />
  </svg>
);

const Spark: FC<{size: number; colour: string}> = ({size, colour}) => (
  <svg width={size} height={size} viewBox="-1 -1 2 2"><path d="M0,-1 Q0.12,-0.12 1,0 Q0.12,0.12 0,1 Q-0.12,0.12 -1,0 Q-0.12,-0.12 0,-1 Z" fill={colour} /></svg>
);

/** Confetti bursts from both sides, all gone by `clear`. Festivals get sparkles, Diwali gets diyas too. */
export const Confetti: FC<{frame: number; at: number; clear: number; colours: string[]; festival: string}> = ({frame, at, clear, colours, festival}) => {
  if (frame < at || frame >= clear) return null;
  const t = (frame - at) / FPS;
  const out = 1 - ramp(frame, clear - 12, clear);
  return (
    <>
      {Array.from({length: festival ? 56 : 90}, (_, i) => {
        const left = i % 2 === 0;
        const a = (left ? -1.05 : -2.09) + (random(`a${i}`) - 0.5) * 1.0;
        const v = 1300 + 1500 * random(`v${i}`);
        const drag = (1 - Math.exp(-2.1 * t)) / 2.1;
        const x = (left ? -20 : 1100) + Math.cos(a) * v * drag;
        const y = 1250 + Math.sin(a) * v * drag + 620 * t * t;
        const size = 16 + 22 * random(`s${i}`);
        const colour = colours[i % colours.length];
        const spin = frame * (6 + 14 * random(`w${i}`)) * (left ? 1 : -1);
        const base: CSSProperties = {position: 'absolute', left: x, top: y, opacity: out};
        if (festival === 'diwali' && i % 4 === 0) return <div key={i} style={base}><Diya size={size * 3} frame={frame} seed={i} /></div>;
        if (festival) return <div key={i} style={{...base, transform: `rotate(${spin / 4}deg) scale(${0.7 + 0.4 * Math.sin(frame / 3 + i)})`}}><Spark size={size * 1.9} colour={colour} /></div>;
        return <div key={i} style={{...base, width: size, height: size * 0.55, borderRadius: i % 5 ? 3 : 20, background: colour, transform: `rotate(${spin}deg) scaleY(${Math.cos(frame / 3 + i)})`}} />;
      })}
    </>
  );
};

/** Last screen: shop, city, handle, "DM to order". A circle of the brand colour opens over everything. */
export const EndCard: FC<{props: Props; frame: number; at: number}> = ({props, frame, at}) => {
  const {shop, style, text} = props;
  const name = useFit(shop.name, 900, 150, 3);
  const city = useFit(shop.city, 800, 60, 1, 400);
  const handle = useFit(shop.handle || ' ', 800, 58);
  const order = useFit(text.order, 700, 66);
  if (frame < at) return null;
  const bg = mix(shop.accent, '#000000', 0.32);
  const ink = inkOn(bg);
  const pop = (d: number): CSSProperties => {
    const k = settle(frame, at + d, 14, 12);
    return {opacity: Math.min(k * 2, 1), transform: `translateY(${(1 - k) * 90}px) scale(${0.8 + 0.2 * k})`};
  };
  const pulse = frame > at + 32 ? 1 + 0.035 * Math.sin((frame - at - 32) / 3.4) : 1;
  return (
    <AbsoluteFill style={{background: bg, clipPath: `circle(${ramp(frame, at - 1, at + 8) ** 1.4 * 1450}px at 540px 1000px)`}}>
      <Pattern kind={style.pattern} colour={shop.accent2} frame={frame} strength={0.13} cy={900} />
      <div style={{position: 'absolute', top: 250, height: 1320, width: W, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
        <div style={pop(4)}>{name.lines.map((l, i) => <Line key={i} tag={`end-name${i}`} size={name.size} style={{color: ink, margin: '0 auto', lineHeight: 1.2}}>{l}</Line>)}</div>
        <div style={{width: 340 * settle(frame, at + 10, 14, 18), height: 8, borderRadius: 4, background: shop.accent2, margin: '34px 0 26px'}} />
        <div style={pop(12)}><Line tag="end-city" size={city.size} weight={400} style={{color: ink}}>{city.lines[0]}</Line></div>
        {shop.handle ? <div style={pop(16)}><Line tag="end-handle" size={handle.size} style={{color: ink}}>{handle.lines[0]}</Line></div> : null}
        <div style={{...pop(21), marginTop: 70}}>
          <Line tag="end-order" size={order.size} style={{background: shop.accent2, color: inkOn(shop.accent2), padding: '20px 64px', borderRadius: 90, transform: `scale(${pulse})`}}>{order.lines[0]}</Line>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/** Music, if the shop owner added any. Fades out over the end card. */
export const Music: FC<{props: Props; end: number; total: number}> = ({props, end, total}) =>
  props.music ? (
    <Html5Audio src={staticFile(props.music)} startFrom={Math.round(props.musicStart * FPS)} volume={(f) => interpolate(f, [end, total - 2], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})} />
  ) : null;
