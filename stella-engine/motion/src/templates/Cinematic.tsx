// D) CINEMATIC: one product, 10 seconds, like a product film. A set with depth, two real close-ups (or one slow
// push-in when the photo is too soft for them),
// a quiet price card, and the shop's own details. Slow and smooth: nothing shakes, slams or bounces.
import type {CSSProperties, FC, ReactNode} from 'react';
import {AbsoluteFill, Img, staticFile, useCurrentFrame} from 'remotion';
import {DeepScene, Dust} from '../lib/backdrop';
import {DARK, LIGHT, contrast, fade, inkOn, mix} from '../lib/colour';
import {WINDOW, camera, closeUpBox, heroBox, pushBox, pushCamera, pushShift, type Box, type Hold} from '../lib/product';
import {SERIF} from '../lib/ready';
import {Music, ProductImage, Sweep} from '../lib/scene';
import {Line, textWidth, useFit} from '../lib/text';
import {cinemaTimes as t, easeOut, ramp, smooth} from '../lib/timing';
import type {Props} from '../lib/types';

export const HOLD_FRAMES = (props: Props): Hold[] => [
  {frame: t.hold1, products: [0]},
  ...(props.closeUps!.length
    ? [t.hold2, t.hold3].map((frame) => ({frame, products: [0], window: WINDOW, label: 'close-up'}))
    : [{frame: t.pushHold, products: [0], label: 'push-in'}]),
  {frame: t.hold4, products: [0]},
];
export const DURATION = () => t.total;

const serif: CSSProperties = {fontFamily: SERIF, fontVariantNumeric: 'lining-nums'};
const caps: CSSProperties = {letterSpacing: '0.2em', textTransform: 'uppercase'};
const go = (f: number, a: number, b: number) => smooth(ramp(f, a, b));
const centred: CSSProperties = {position: 'absolute', left: 0, width: 1080, display: 'flex', flexDirection: 'column', alignItems: 'center'};

/** Wide-spaced small capitals. The width of the spacing is counted, so it always fits. */
const Caps: FC<{tag: string; text: string; size: number; max: number; style?: CSSProperties}> = ({tag, text, size, max, style}) => {
  const up = text.toUpperCase();
  const wide = (s: number) => textWidth(up, s, 700) + [...up].length * s * 0.2;
  const s = Math.max(Math.min(size, (size * max) / wide(size)), 22);
  const fit = useFit(up, max - [...up].length * s * 0.2, s, 1, 700, Math.min(s, 22));
  return <Line tag={tag} size={fit.size} style={{...caps, marginRight: '-0.2em', ...style}}>{fit.lines[0]}</Line>;
};

/** Phone handset, and the same inside a speech bubble for WhatsApp. */
const HANDSET = 'M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z';
const Icon: FC<{kind: 'phone' | 'whatsapp'; size: number; colour: string}> = ({kind, size, colour}) => (
  <svg width={size} height={size} viewBox="0 0 24 24">
    {kind === 'phone' ? <path d={HANDSET} fill={colour} /> : (
      <>
        <path d="M12 1.6a10.3 10.3 0 0 0-8.9 15.5L1.7 22.3l5.3-1.4A10.3 10.3 0 1 0 12 1.6Z" fill="#25D366" />
        <g transform="translate(5.6 5.6) scale(0.54)"><path d={HANDSET} fill="#fff" /></g>
      </>
    )}
  </svg>
);

/** Shop name · area · phone. On one line if it fits, otherwise on two. The phone is never shortened. */
const Strip: FC<{props: Props; opacity: number}> = ({props, opacity}) => {
  const {shop} = props;
  const dark = mix(shop.accent, '#000000', 0.6);
  const rest = `  ·  ${shop.area}  ·  ${shop.phone}`;
  let size = 42;
  const width = (s: number) => textWidth(shop.name, s, 600, SERIF) * 1.03 + textWidth(rest, s * 0.76, 400) * 1.02;
  while (size > 32 && width(size) > 880) size -= 1;
  const one = width(size) <= 880;
  const name = useFit(shop.name, 860, 40, 1, 600, 26, SERIF);
  const phone = `  ·  ${shop.phone}`;
  const area = useFit(shop.area, 860 - textWidth(phone, 28, 400), 28, 1, 400, 24);
  if (opacity <= 0) return null;
  const h = one ? 84 : 118;
  return (
    <div style={{position: 'absolute', left: 60, width: 960, top: 1500 - h / 2, height: h, opacity, display: 'flex', flexDirection: one ? 'row' : 'column', alignItems: 'center', justifyContent: 'center',
      background: fade(dark, 0.72), borderTop: `1.5px solid ${fade(shop.accent2, 0.85)}`, borderBottom: `1.5px solid ${fade(shop.accent2, 0.85)}`}}>
      <Line tag="strip-name" size={one ? size : name.size} weight={600} style={{...serif, color: LIGHT, lineHeight: 1.25}}>{one ? shop.name : name.lines[0]}</Line>
      {one
        ? <Line tag="strip-contact" size={size * 0.76} weight={400} style={{color: LIGHT}}>{rest}</Line>
        : <Line tag="strip-contact" size={28} weight={400} style={{color: LIGHT, lineHeight: 1.25}}>{area.lines[0] + phone}</Line>}
    </div>
  );
};

const PriceCard: FC<{props: Props; frame: number}> = ({props, frame}) => {
  const {shop, text, products: [p]} = props;
  const dark = mix(shop.accent, '#000000', 0.62);
  const gold = contrast(shop.accent2, dark) > 4 ? shop.accent2 : LIGHT;
  const price = useFit(p.price || p.name || ' ', text.mrp ? 470 : 760, 112, 1, 600, 40, SERIF);
  const seen = go(frame, 136, 154) * (1 - go(frame, 190, t.cardOut));
  if (seen <= 0 || !(p.price || text.offer)) return null;
  const line = go(frame, 142, 158);
  return (
    <div style={{...centred, top: 262, height: 244, justifyContent: 'center', opacity: seen, transform: `translateY(${18 * (1 - go(frame, 136, 158))}px)`}}>
      <div style={{position: 'relative', minWidth: 560, padding: '20px 64px 22px', background: fade(dark, 0.78), display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
        <div style={{position: 'absolute', inset: 10, border: `1.5px solid ${gold}`, clipPath: `inset(0 ${50 * (1 - line)}% 0 ${50 * (1 - line)}%)`}} />
        {text.offer ? <Caps tag="card-offer" text={text.offer} size={30} max={700} style={{color: gold, marginTop: 6}} /> : null}
        <div style={{display: 'flex', alignItems: 'baseline', gap: 30}}>
          <Line tag="card-price" size={price.size} weight={600} style={{...serif, color: LIGHT, lineHeight: 1.16}}>{price.lines[0]}</Line>
          {text.mrp && p.price ? <Line tag="card-mrp" size={36} weight={400} style={{color: mix(LIGHT, dark, 0.25), textDecoration: 'line-through', textDecorationThickness: 2}}>{`MRP ${text.mrp}`}</Line> : null}
        </div>
      </div>
    </div>
  );
};

const EndCard: FC<{props: Props; frame: number}> = ({props, frame}) => {
  const {shop} = props;
  const dark = mix(shop.accent, '#000000', 0.7);
  const gold = contrast(shop.accent2, dark) > 4 ? shop.accent2 : LIGHT;
  const name = useFit(shop.name, 860, 108, 2, 600, 44, SERIF);
  const place = useFit(shop.city && shop.city !== shop.area ? `${shop.area}, ${shop.city}` : shop.area, 860, 44, 1);
  const address = useFit(shop.address, 820, 36, 3, 400);
  const seen = go(frame, t.end, t.endDone);
  if (seen <= 0) return null;
  const rise = (i: number): CSSProperties => {
    const k = easeOut(ramp(frame, t.endDone + i * 2, t.endDone + 20 + i * 2));
    return {opacity: k, transform: `translateY(${26 * (1 - k)}px)`};
  };
  const contact = (kind: 'phone' | 'whatsapp', number: string, i: number): ReactNode => (
    <div style={{...rise(i), display: 'flex', alignItems: 'center', gap: 22, marginTop: 12}}>
      <Icon kind={kind} size={kind === 'phone' ? 46 : 54} colour={gold} />
      <Line tag={`end-${kind}`} size={54} style={{color: LIGHT, letterSpacing: '0.03em'}}>{number}</Line>
    </div>
  );
  return (
    <AbsoluteFill style={{opacity: seen}}>
      <Img src={staticFile(props.scene!.soft)} style={{position: 'absolute', inset: 0, width: 1080, height: 1920, transform: `scale(${1.04 + 0.04 * ramp(frame, t.end, t.total)})`}} />
      <AbsoluteFill style={{background: `linear-gradient(${fade(dark, 0.74)}, ${fade(dark, 0.9)})`}} />
      {frame >= t.endDone ? (
        <div style={{...centred, top: 256, height: 1308, justifyContent: 'center'}}>
          <div style={rise(0)}>
            {props.logo
              ? <Img src={staticFile(props.logo)} style={{maxWidth: 420, maxHeight: 210, display: 'block'}} />
              : (
                <div style={{width: 196, height: 196, borderRadius: '50%', border: `2px solid ${gold}`, boxShadow: `inset 0 0 0 9px ${fade(dark, 0.01)}, inset 0 0 0 10.5px ${fade(gold, 0.6)}`, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                  <Line tag="end-monogram" size={82} weight={500} style={{...serif, color: gold, lineHeight: 1.1}}>{props.initials}</Line>
                </div>
              )}
          </div>
          <div style={{...rise(1), marginTop: 30}}>
            {name.lines.map((l, i) => <Line key={i} tag={`end-name${i}`} size={name.size} weight={600} style={{...serif, color: LIGHT, margin: '0 auto', lineHeight: 1.18}}>{l}</Line>)}
          </div>
          <div style={{width: 260 * go(frame, 220, 246), height: 2, background: gold, margin: '28px 0 24px'}} />
          <div style={rise(3)}><Line tag="end-area" size={place.size} style={{color: LIGHT}}>{place.lines[0]}</Line></div>
          <div style={{...rise(4), marginTop: 6}}>
            {address.lines.map((l, i) => <Line key={i} tag={`end-address${i}`} size={address.size} weight={400} style={{color: mix(LIGHT, dark, 0.14), margin: '0 auto'}}>{l}</Line>)}
          </div>
          <div style={{height: 26}} />
          {contact('phone', shop.phone, 5)}
          {contact('whatsapp', shop.whatsapp, 6)}
          <div style={{...rise(8), marginTop: 46, border: `1.5px solid ${gold}`, padding: '16px 44px'}}>
            <Line tag="end-order" size={38} style={{color: gold}}>Call or WhatsApp to order</Line>
          </div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

/** The set, the shadow and the product standing on it. */
const Standing: FC<{props: Props; frame: number; box: Box; zoom: number; pan: number}> = ({props, frame, box, zoom, pan}) => {
  const {under} = props.scene!;
  return (
    <>
      <DeepScene scene={props.scene!} frame={frame} zoom={zoom} pan={pan} />
      <Dust scene={props.scene!} frame={frame} />
      <Img src={staticFile(under.src)} style={{position: 'absolute', left: 0, top: 0, maxWidth: 'none', width: under.w, height: under.h, transformOrigin: '0 0',
        transform: `translate(${box.x + under.x * box.scale}px, ${box.y + under.y * box.scale}px) scale(${under.scale * box.scale})`}} />
      <ProductImage product={props.products[0]} box={box} />
    </>
  );
};

/** Instead of close-ups: the whole item, nearer, still standing on its surface. */
const PushIn: FC<{props: Props; frame: number}> = ({props, frame}) => {
  const box = pushBox(frame, props);
  const up = pushShift(props);
  return (
    <div style={{position: 'absolute', left: 0, top: 0, width: WINDOW[2], height: WINDOW[3], overflow: 'hidden', opacity: go(frame, t.in1, t.in1Done)}}>
      <div style={{position: 'absolute', left: 0, top: -up, width: 1080, height: 1920}}>
        <Standing props={props} frame={frame} box={{...box, y: box.y + up}} {...pushCamera(frame, props)} />
      </div>
      <Sweep product={props.products[0]} box={box} progress={smooth(ramp(frame, 60, 86))} strength={0.22} />
    </div>
  );
};

/** One close-up: the product's own pixels, nothing over them except one soft light after the hold. */
const CloseUp: FC<{props: Props; frame: number; i: number}> = ({props, frame, i}) => {
  const [from, to, sweep] = i === 0 ? [t.in1, t.in1Done, t.sweep1] : [t.in2, t.in2Done, t.sweep2];
  const box = closeUpBox(frame, props, i);
  return (
    <div style={{position: 'absolute', left: 0, top: 0, width: WINDOW[2], height: WINDOW[3], overflow: 'hidden', opacity: go(frame, from, to)}}>
      <Img src={staticFile(props.scene!.soft)} style={{position: 'absolute', left: -80, top: -200, width: 1240}} />
      <ProductImage product={props.products[0]} box={box} />
      <Sweep product={props.products[0]} box={box} progress={smooth(ramp(frame, sweep, sweep + 22))} strength={0.22} />
    </div>
  );
};

export const Cinematic: FC<Props> = (props) => {
  const f = useCurrentFrame();
  const {scene, shop, products: [p]} = props;
  const accentDark = mix(shop.accent, '#000000', 0.62);
  const head = useFit(props.headline || p.name || shop.name, 900, 98, 2, 600, 40, SERIF);
  const third = useFit(p.name || props.headline || shop.name, 900, 88, 1, 600, 36, SERIF);
  if (!scene || !props.closeUps || !props.item) {
    return <AbsoluteFill style={{background: '#222', color: 'white', font: '48px sans-serif', padding: 80, paddingTop: 300}}>This job has no scene. Run stella.py with --template cinematic, then preview again.</AbsoluteFill>;
  }
  const hero = f < t.in1Done || f >= t.back;
  const ink = inkOn(scene.top);
  const headOut = 1 - go(f, t.go, t.hookOut);
  const close = 1 - go(f, t.back, t.backDone);
  const nameIn = go(f, 44, 56) * (1 - go(f, 116, t.back));
  const glow = fade(ink === DARK ? LIGHT : DARK, 0.45);
  return (
    <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
      <AbsoluteFill style={{opacity: 1 - go(f, t.dim, t.total - 1)}}>
        {hero && f < t.endDone ? (
          <>
            <Standing props={props} frame={f} box={heroBox(f, props)} {...camera(f, props)} />
          </>
        ) : null}

        {/* The opening line, complete on the very first frame. */}
        {headOut > 0 ? (
          <div style={{...centred, top: 262, opacity: headOut, transform: `translateY(${-14 * (1 - headOut)}px)`, textShadow: `0 0 34px ${glow}`}}>
            <Caps tag="hook-label" text={shop.name} size={28} max={820} style={{color: ink, marginBottom: 6}} />
            {head.lines.map((l, i) => <Line key={i} tag={`hook${i}`} size={head.size} weight={600} style={{...serif, color: ink, lineHeight: 1.1}}>{l}</Line>)}
          </div>
        ) : null}

        {f >= t.in1 && f < t.backDone ? (
          <AbsoluteFill style={{opacity: close}}>
            <div style={{position: 'absolute', left: 0, top: WINDOW[3], width: 1080, height: 1920 - WINDOW[3], overflow: 'hidden', opacity: go(f, t.in1, t.in1Done)}}>
              <Img src={staticFile(scene.soft)} style={{position: 'absolute', left: 0, top: -WINDOW[3], width: 1080, height: 1920}} />
              <AbsoluteFill style={{background: fade(accentDark, 0.88), borderTop: `2px solid ${shop.accent2}`}} />
            </div>
            {props.closeUps.length ? <CloseUp props={props} frame={f} i={0} /> : <PushIn props={props} frame={f} />}
            {props.closeUps.length && f >= t.in2 ? <CloseUp props={props} frame={f} i={1} /> : null}
          </AbsoluteFill>
        ) : null}
        {nameIn > 0 ? (
          <div style={{...centred, top: 1246, height: 180, justifyContent: 'center', opacity: nameIn, transform: `translateY(${12 * (1 - go(f, 44, 60))}px)`}}>
            <Line tag="name" size={third.size} weight={600} style={{...serif, color: LIGHT, lineHeight: 1.2}}>{third.lines[0]}</Line>
            <div style={{width: 220 * go(f, 48, 72), height: 2, background: shop.accent2, marginTop: 12}} />
          </div>
        ) : null}

        <PriceCard props={props} frame={f} />
        <EndCard props={props} frame={f} />
        <Strip props={props} opacity={go(f, 8, t.hold1) * (1 - go(f, t.cardOut, 209))} />
      </AbsoluteFill>
      <Music props={props} end={t.end} total={t.total} />
    </AbsoluteFill>
  );
};
