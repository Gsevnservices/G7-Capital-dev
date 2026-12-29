// C) OFFER BLAST: one product, 8 seconds. Giant offer, product drops and bounces, MRP is struck out if there is one, stamp, confetti.
import type {FC} from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {DARK, LIGHT, contrast, inkOn, mix} from '../lib/colour';
import {productBox, type Hold} from '../lib/product';
import {Backdrop, Confetti, EndCard, Music, Pattern, ProductImage, Puff, Shadow, Surface} from '../lib/scene';
import {Line, Sticker, slam, useFit} from '../lib/text';
import {offerTimes, ramp, settle, shake, smooth} from '../lib/timing';
import type {Props} from '../lib/types';

/** After the bounce has settled, and again after the last confetti has gone. */
export const HOLD_FRAMES = (props: Props): Hold[] => {
  const t = offerTimes(props);
  return [t.hold1, t.hold2].map((frame) => ({frame, products: [0]}));
};
export const DURATION = (props: Props) => offerTimes(props).total;

export const OfferBlast: FC<Props> = (props) => {
  const f = useCurrentFrame();
  const t = offerTimes(props);
  const {shop, style, text} = props;
  const product = props.products[0];
  const box = productBox(f, props, 'OfferBlast');
  const rest = productBox(t.hold1, props, 'OfferBlast')!;
  const [ax, ay] = shake(f, t.land, 12);
  const [bx, by] = shake(f, t.stamp);

  const giant = useFit(text.offer, 960, 460, 2);
  const name = useFit(product.name || ' ', 624, 52);
  const old = useFit(text.mrp ? `MRP ${text.mrp}` : ' ', 480, 50);
  const now = useFit(product.price || ' ', 600, 112);

  // Giant offer: there at frame 0, throbs, then flies up while a one-line headline takes over.
  const headFit = useFit(text.offer, 940, 190);
  const out = ramp(f, 15, 24);
  const k = settle(f, 20, 13, 12);
  const height = giant.lines.length * giant.size * 1.06;
  const throb = 1 + 0.05 * Math.max(0, Math.cos(f / 2.4)) * (1 - ramp(f, 10, 16));
  const panel = 1 - smooth(ramp(f, 14, 28));
  const bg = mix(shop.accent, '#000000', 0.12);
  const headline = contrast(shop.accent2, bg) > 3 ? shop.accent2 : inkOn(bg);
  const strike = ramp(f, t.strike, t.strike + 7);

  return (
    <AbsoluteFill style={{background: bg, overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `translate(${ax + bx}px, ${ay + by}px)`}}>
        <Backdrop top={bg} bottom={mix(shop.accent, '#000000', 0.45)} glow={mix(shop.accent, '#ffffff', 0.45)} kind="rays" frame={f * 2} tint={shop.accent2} strength={0.2} />
        <Surface props={props} box={box ?? rest} arrive={settle(f, 14, 14, 17)} />
        <AbsoluteFill style={{background: shop.accent, opacity: panel}}><Pattern kind="rays" colour={shop.accent2} frame={f * 5} strength={0.26} cy={910} /></AbsoluteFill>
        <Puff frame={f} at={t.land} x={540} y={rest.y + (product.h - product.pad) * rest.scale} colour={LIGHT} />
        {out < 1 ? (
          <div style={{position: 'absolute', width: 1080, top: 910 - height / 2, height, display: 'flex', flexDirection: 'column', alignItems: 'center', opacity: 1 - out ** 3, transform: `translateY(${-560 * out * out}px) scale(${(1 - 0.7 * out) * throb})`}}>
            {giant.lines.map((l, i) => <Line key={i} tag={`offer${i}`} size={giant.size} style={{lineHeight: 1.06, color: headline}}>{l}</Line>)}
          </div>
        ) : null}
        {k > 0 ? (
          <div style={{position: 'absolute', width: 1080, top: 256, height: 262, display: 'flex', alignItems: 'center', justifyContent: 'center', opacity: Math.min(k * 2, 1), transform: `scale(${(0.4 + 0.6 * k) * (1 + 0.03 * Math.max(0, 1 - Math.abs(f - t.stamp - 3) / 5))})`}}>
            <Line tag="offer-small" size={headFit.size} style={{color: headline}}>{headFit.lines[0]}</Line>
          </div>
        ) : null}
      </AbsoluteFill>

      {box ? <><Shadow props={props} product={product} box={box} /><ProductImage product={product} box={box} /></> : null}

      <AbsoluteFill style={{transform: `translate(${bx}px, ${by}px)`}}>
        {/* Left column: name, MRP with a line through it (only if the photo name has one), price. */}
        {product.name && f >= 60 ? (
          <div style={{position: 'absolute', left: 64, top: 1282, transform: `translateX(${(1 - settle(f, 60, 12, 16)) * -760}px)`}}>
            <Line tag="name" size={name.size} style={{background: LIGHT, color: DARK, padding: '2px 26px', borderRadius: 16}}>{name.lines[0]}</Line>
          </div>
        ) : null}
        {text.mrp && f >= t.old ? (
          <div style={{position: 'absolute', left: 64, top: 1360, transform: `scale(${settle(f, t.old, 9, 12)})`, transformOrigin: '0 50%'}}>
            <Line tag="old" size={old.size} style={{background: mix(LIGHT, DARK, 0.12), color: DARK, padding: '0 24px', borderRadius: 14}}>{old.lines[0]}</Line>
            <div style={{position: 'absolute', left: 12, right: 12, top: '46%', height: 8, borderRadius: 4, background: '#D32020', transform: `rotate(-6deg) scaleX(${strike})`, transformOrigin: '0 50%'}} />
          </div>
        ) : null}
        {product.price && f >= t.price - 5 ? (
          <div style={{position: 'absolute', left: 64, top: text.mrp ? 1440 : 1390, transformOrigin: '0 50%', ...slam(f, t.price)}}>
            <Line tag="price" size={now.size} style={{background: shop.accent2, color: inkOn(shop.accent2), padding: '0 34px', borderRadius: 20, lineHeight: 1.12}}>{now.lines[0]}</Line>
          </div>
        ) : null}
        {f >= t.stamp - 5 ? (
          <div style={{position: 'absolute', left: 760, top: 1300, ...slam(f, t.stamp)}}>
            <div style={{transform: 'rotate(-12deg)'}}><Sticker kind={style.sticker} colour={LIGHT} text={text.offer} size={256} tag="stamp" /></div>
          </div>
        ) : null}
      </AbsoluteFill>
      <Confetti frame={f} at={t.burst} clear={t.clear} colours={[shop.accent2, LIGHT, mix(shop.accent, '#ffffff', 0.4), '#FFC542']} festival={props.festival} />
      <EndCard props={props} frame={f} at={t.end} />
      <Music props={props} end={t.end} total={t.total} />
    </AbsoluteFill>
  );
};
