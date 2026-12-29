// B) COLLECTION: 3 to 6 products, 10 to 15 seconds. Title, one product per beat, everyone in a grid, end card.
import type {FC} from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {DARK, LIGHT, inkOn, mix} from '../lib/colour';
import {GRID_LABEL, SLIDE, gridCell, productBox, slides, type Hold} from '../lib/product';
import {Backdrop, EndCard, Music, Pattern, ProductImage, Shadow} from '../lib/scene';
import {Hook, Line, slam, useFit} from '../lib/text';
import {collectionTimes, ramp, settle} from '../lib/timing';
import type {Product, Props} from '../lib/types';

/** One per product in the middle of its beat, then the grid with every product. */
export const HOLD_FRAMES = (props: Props): Hold[] => {
  const t = collectionTimes(props);
  const each = props.products.map((_, i) => ({frame: Math.round((t.cuts[i] + t.cuts[i + 1]) / 2), products: [i]}));
  return [...each, {frame: t.gridHold, products: props.products.map((_, i) => i)}];
};
export const DURATION = (props: Props) => collectionTimes(props).total;

/** Backdrop for product i: brand colour, scene colour and price colour take turns. */
const looks = ({shop, style}: Props, i: number) => {
  const base = [mix(shop.accent, '#ffffff', 0.12), style.bg[0], mix(shop.accent2, '#ffffff', 0.25)][i % 3];
  return {top: base, bottom: mix(base, '#000000', 0.2), glow: mix(base, '#ffffff', 0.55), tint: i % 3 === 1 ? shop.accent : mix(base, '#ffffff', 0.5)};
};

/** Name and price for the product on show: they pop in one after the other. */
const Chip: FC<{product: Product; props: Props; f: number; from: number}> = ({product, props: {shop}, f, from}) => {
  const name = useFit(product.name || ' ', 880, 66);
  const price = useFit(product.price || ' ', 800, 116);
  const a = settle(f, from + 1, 9, 13);
  return (
    <div style={{position: 'absolute', left: 0, width: 1080, top: 1284, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10}}>
      {product.name ? <Line tag="name" size={name.size} style={{background: LIGHT, color: DARK, padding: '4px 32px', borderRadius: 18, transform: `translateY(${(1 - a) * 120}px) scale(${0.7 + 0.3 * a})`, opacity: Math.min(1, a * 2)}}>{name.lines[0]}</Line> : null}
      {product.price && f >= from + 3 ? <div style={slam(f, from + 8)}><Line tag="price" size={price.size} style={{background: shop.accent2, color: inkOn(shop.accent2), padding: '0 40px', borderRadius: 22, boxShadow: `0 0 0 6px ${LIGHT}`}}>{price.lines[0]}</Line></div> : null}
    </div>
  );
};

/** One cell of the final grid: white card, name and price. The product itself is drawn on top later. */
const Cell: FC<{product: Product; props: Props; f: number; i: number}> = ({product, props, f, i}) => {
  const {shop, products} = props;
  const [l, t, r, b] = gridCell(i, products.length);
  const name = useFit(product.name || ' ', r - l - 40, 34, 1, 700, 24);
  const price = useFit(product.price || ' ', r - l - 60, 44);
  const {finale} = collectionTimes(props);
  const k = settle(f, finale + i * 3, 14, 14);
  // Prices light up one after the other, round and round, so the grid stays alive.
  const turn = (f - finale - 24 - i * 7) % (products.length * 7 + 6);
  const pop = f > finale + 24 + i * 7 ? 1 + 0.1 * Math.max(0, Math.sin((turn / 9) * Math.PI)) * (turn < 9 ? 1 : 0) : 1;
  return (
    <div style={{position: 'absolute', left: l, top: t, width: r - l, height: b - t, borderRadius: 30, background: LIGHT, transform: `scale(${k})`}}>
      <div style={{position: 'absolute', bottom: 8, width: '100%', height: GRID_LABEL - 8, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
        {product.name ? <Line tag={`grid-name${i}`} size={name.size} style={{color: DARK, lineHeight: 1.25}}>{name.lines[0]}</Line> : null}
        {product.price ? <Line tag={`grid-price${i}`} size={price.size} style={{background: shop.accent2, color: inkOn(shop.accent2), padding: '0 20px', borderRadius: 12, marginTop: 4, lineHeight: 1.25, transform: `scale(${pop})`}}>{price.lines[0]}</Line> : null}
      </div>
    </div>
  );
};

export const Collection: FC<Props> = (props) => {
  const f = useCurrentFrame();
  const t = collectionTimes(props);
  const {shop, style, text, products} = props;
  const n = products.length;
  const now = f < t.cuts[0] ? -1 : f >= t.finale ? n : t.cuts.findLastIndex((c) => f >= c);
  const heading = useFit(text.title, 900, 64);
  const showing = now >= 0 && now < n;
  // During a slide the old and new backdrop move together with their products.
  const push = showing && slides(now) ? settle(f, t.cuts[now], SLIDE, 20) : 1;
  const panel = (i: number, x: number) => {
    const c = looks(props, i);
    return (
      <AbsoluteFill key={i} style={{transform: `translateX(${x}px)`, overflow: 'hidden'}}>
        <Backdrop top={c.top} bottom={c.bottom} glow={c.glow} kind={style.pattern} frame={f * 2} tint={c.tint} strength={0.24} />
      </AbsoluteFill>
    );
  };
  const draw = (i: number, strength = 1) => {
    const box = productBox(f, props, 'Collection', i);
    return box ? <AbsoluteFill key={i}><Shadow props={props} product={products[i]} box={box} strength={strength} /><ProductImage product={products[i]} box={box} /></AbsoluteFill> : null;
  };

  return (
    <AbsoluteFill style={{background: shop.accent, overflow: 'hidden'}}>
      {now === -1 ? (
        <>
          <Pattern kind={style.pattern} colour={shop.accent2} frame={f * 4} strength={0.24} cy={910} />
          <Hook frame={f} text={text.title} colour={shop.accent2} />
        </>
      ) : null}
      {showing ? (
        <>
          {push < 1 ? panel(now - 1, Math.round(-1080 * push)) : null}
          {panel(now, push < 1 ? Math.round(1080 * (1 - push)) : 0)}
          {push < 1 ? draw(now - 1) : null}
          {draw(now)}
          {/* A thin bar per product shows how far along we are. */}
          <div style={{position: 'absolute', top: 372, left: 110, width: 860, display: 'flex', gap: 12}}>
            {products.map((_, i) => <div key={i} style={{flex: 1, height: 10, borderRadius: 5, background: 'rgba(28,24,22,0.25)', overflow: 'hidden'}}><div style={{height: 10, background: LIGHT, width: `${100 * ramp(f, t.cuts[i], t.cuts[i + 1])}%`}} /></div>)}
          </div>
          <Chip key={now} product={products[now]} props={props} f={f} from={t.cuts[now]} />
        </>
      ) : null}
      {now === n ? (
        <>
          <Backdrop top={shop.accent} bottom={mix(shop.accent, '#000000', 0.35)} glow={mix(shop.accent, '#ffffff', 0.3)} kind={style.pattern} frame={f * 2} tint={shop.accent2} strength={0.16} />
          {products.map((p, i) => <Cell key={i} product={p} props={props} f={f} i={i} />)}
          {products.map((_, i) => draw(i, 0.8))}
        </>
      ) : null}
      {now >= 0 ? (
        <div style={{position: 'absolute', top: 262, width: 1080, display: 'flex', justifyContent: 'center', transform: `translateY(${(1 - settle(f, t.cuts[0], 12, 15)) * -200}px)`}}>
          <Line tag="heading" size={heading.size} style={{background: LIGHT, color: DARK, padding: '4px 34px', borderRadius: 60}}>{heading.lines[0]}</Line>
        </div>
      ) : null}
      <EndCard props={props} frame={f} at={t.end} />
      <Music props={props} end={t.end} total={t.total} />
    </AbsoluteFill>
  );
};
