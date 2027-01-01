// Waits until fonts and product pictures are loaded, so no frame is ever drawn half ready.
import {createContext, useContext, useEffect, useState, type FC, type ReactNode} from 'react';
import {AbsoluteFill, cancelRender, continueRender, delayRender, staticFile} from 'remotion';
import bold from '../../../fonts/NotoSans-Bold.ttf';
import serif from '../../../fonts/PlayfairDisplay.ttf';
import regular from '../../../fonts/NotoSans-Regular.ttf';
import hindiBold from '../../../fonts/NotoSansDevanagari-Bold.ttf';
import hindiRegular from '../../../fonts/NotoSansDevanagari-Regular.ttf';
import type {Props} from './types';

export const FONT = 'Stella, StellaHindi';
export const SERIF = 'StellaSerif, StellaHindi, Stella';
const Pictures = createContext<Record<string, HTMLImageElement>>({});
export const usePicture = (src: string) => useContext(Pictures)[src];

const picture = async (src: string) => {
  const im = new Image();
  im.src = staticFile(src);
  await im.decode();
  return [src, im] as const;
};

const loadAll = async (props: Props) => {
  const faces = [['Stella', bold, '700'], ['Stella', regular, '400'], ['StellaHindi', hindiBold, '700'], ['StellaHindi', hindiRegular, '400'],
    ['StellaSerif', serif, '400 900']];
  await Promise.all(faces.map(async ([family, url, weight]) => {
    (document.fonts as unknown as Set<FontFace>).add(await new FontFace(family, `url(${url})`, {weight}).load());
  }));
  const files = props.products.flatMap((p) => [p.src, p.shadow, ...Object.values(p.sharp)]);
  if (props.scene) files.push(props.scene.src, props.scene.soft, props.scene.travel, props.scene.under.src);
  if (props.logo) files.push(props.logo);
  return Object.fromEntries(await Promise.all([...new Set(files)].map(picture)));
};

export const Ready: FC<{props: Props; children: ReactNode}> = ({props, children}) => {
  const [handle] = useState(() => delayRender('Loading fonts and product pictures'));
  const [pics, setPics] = useState<Record<string, HTMLImageElement> | null>(null);
  useEffect(() => {
    loadAll(props).then(setPics, cancelRender);
  }, [props]);
  useEffect(() => {
    if (pics) continueRender(handle);
  }, [pics, handle]);
  if (!props.products.length) {
    return (
      <AbsoluteFill style={{background: '#222', color: 'white', font: '48px sans-serif', padding: 80, paddingTop: 300}}>
        No product yet. Run stella.py first, then: npm run preview
      </AbsoluteFill>
    );
  }
  return pics ? <Pictures.Provider value={pics}>{children}</Pictures.Provider> : null;
};
