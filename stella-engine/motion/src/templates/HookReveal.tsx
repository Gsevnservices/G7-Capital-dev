// A) HOOK REVEAL: one product, 9 seconds. Hook text first, product whips in, price slams, closer look.
import type {FC} from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {DARK, LIGHT, inkOn} from '../lib/colour';
import {productBox, type Hold} from '../lib/product';
import {Backdrop, EndCard, Music, Pattern, ProductImage, Shadow, Streaks, Surface, Sweep} from '../lib/scene';
import {Hook, Line, Sticker, Typed, slam, useFit} from '../lib/text';
import {hookTimes, ramp, settle, shake, smooth} from '../lib/timing';
import type {Props} from '../lib/types';

/** Moments when the product is still, sharp, fully visible, with nothing over it. */
export const HOLD_FRAMES = (props: Props): Hold[] => {
  const t = hookTimes(props);
  return [t.hold1, t.hold2, t.hold3].map((frame) => ({frame, products: [0]}));
};
export const DURATION = (props: Props) => hookTimes(props).total;

export const HookReveal: FC<Props> = (props) => {
  const f = useCurrentFrame();
  const t = hookTimes(props);
  const {shop, style, text} = props;
  const product = props.products[0];
  const box = productBox(f, props, 'HookReveal');
  const rest = productBox(t.hold1, props, 'HookReveal')!;
  const [sx, sy] = shake(f, t.price);

  const left = text.offer ? 680 : 952;                                   // room for the sticker
  const name = useFit(product.name || ' ', left - 56, 62);
  const price = useFit(product.price || ' ', left - 80, 128);
  const shopName = useFit(shop.name, 860, 58);
  const wipe = smooth(ramp(f, t.whip - 2, t.whip + 12));                 // brand colour leaves to the left
  const stick = settle(f, t.sticker, 20, 9);
  const top = settle(f, t.push + 4, 14, 14);
  const pulse = 1 + 0.05 * Math.max(0, Math.sin(((f - t.price - 14) / 15) * 2 * Math.PI)) * (f > t.price + 14 ? 1 : 0);   // price keeps beating

  return (
    <AbsoluteFill style={{background: style.bg[1], overflow: 'hidden'}}>
      <AbsoluteFill style={{transform: `translate(${sx}px, ${sy}px)`}}>
        <Backdrop top={style.bg[0]} bottom={style.bg[1]} glow={style.glow} kind={style.pattern} frame={f} tint={shop.accent} strength={0.1} />
        <Surface props={props} box={box ?? rest} />
        {wipe < 1 ? (
          <AbsoluteFill style={{background: shop.accent, width: 1500, left: -210, transform: `translateX(${-1700 * wipe}px) skewX(-8deg)`, borderRight: `26px solid ${shop.accent2}`}}>
            <div style={{position: 'absolute', left: 210, width: 1080, height: 1920, transform: 'skewX(8deg)'}}>
              <Pattern kind={style.pattern} colour={shop.accent2} frame={f * 3} strength={0.22} cy={910} />
            </div>
          </AbsoluteFill>
        ) : null}
        <Streaks frame={f} at={t.whip} colours={[shop.accent2, LIGHT, shop.accent]} />
      </AbsoluteFill>

      {box ? <><Shadow props={props} product={product} box={box} /><ProductImage product={product} box={box} /><Sweep product={product} box={box} progress={f < t.hold2 ? ramp(f, t.sweep, t.sweep + 18) : ramp(f, t.hold2 + 6, t.hold2 + 24)} /></> : null}

      <AbsoluteFill style={{transform: `translate(${sx}px, ${sy}px)`}}>
        <Hook frame={f} text={text.hook} colour={shop.accent2} shrink={16} leave={t.push - 8} />

        {/* Closer look: the shop's name takes the hook's place, in a slim bar above the product. */}
        {f >= t.push + 4 ? (
          <div style={{position: 'absolute', top: 256, width: 1080, display: 'flex', justifyContent: 'center', transform: `translateY(${(1 - top) * -160}px)`, opacity: Math.min(top * 2, 1)}}>
            <Line tag="shop" size={shopName.size} style={{background: shop.accent, color: inkOn(shop.accent), padding: '6px 34px', borderRadius: 60}}>{shopName.lines[0]}</Line>
          </div>
        ) : null}

        {/* Name, then price. Left when there is an offer sticker, centred when there is none. */}
        <div style={{position: 'absolute', left: 64, top: 1284, width: left, display: 'flex', flexDirection: 'column', alignItems: text.offer ? 'flex-start' : 'center'}}>
          {product.name && f >= t.name ? (
            <Line tag="name" size={name.size} style={{background: LIGHT, color: DARK, padding: '4px 28px', borderRadius: 18}}>
              <Typed frame={f} at={t.name} text={name.lines[0]} />
            </Line>
          ) : null}
          {product.price && f >= t.price - 5 ? (
            <div style={{position: 'absolute', top: 100, ...slam(f, t.price)}}>
              <Line tag="price" size={price.size} style={{background: shop.accent2, color: inkOn(shop.accent2), padding: '0 40px', borderRadius: 24, transform: `scale(${pulse})`, transformOrigin: '0 50%'}}>{price.lines[0]}</Line>
            </div>
          ) : null}
        </div>
        {text.offer && f > t.sticker ? (
          <div style={{position: 'absolute', left: 764, top: 1306, transform: `scale(${stick}) rotate(${-10 + (1 - stick) * 400 + 3 * Math.sin(f / 9)}deg)`}}>
            <Sticker kind={style.sticker} colour={shop.accent} text={text.offer} size={250} />
          </div>
        ) : null}
      </AbsoluteFill>
      <EndCard props={props} frame={f} at={t.end} />
      <Music props={props} end={t.end} total={t.total} />
    </AbsoluteFill>
  );
};
