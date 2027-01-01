// Lists the templates for Remotion. Each reel's length comes from its own timing.
import {useEffect, type FC} from 'react';
import {Composition, useCurrentFrame} from 'remotion';
import {Ready} from './lib/ready';
import {FPS} from './lib/timing';
import type {Props, Template} from './lib/types';
import {COMPONENTS, DURATION} from './templates';

const empty: Props = {
  shop: {name: '', city: '', area: '', address: '', phone: '', whatsapp: '', handle: '', accent: '#8A3F60', accent2: '#C9A84C'},
  style: {bg: ['#E9DFD2', '#CDB9A3'], glow: '#FFF6E8', surface: 'table', surfaceTop: '#F4ECE1', surfaceSide: '#D9C8B4', shadow: '#2E2118', pattern: 'rays', sticker: 'burst'},
  text: {hook: '', title: '', order: '', offer: '', mrp: ''},
  festival: '', products: [], beats: [], music: '', musicStart: 0,
};

/** Tests only: print where every text sits, so text overlaps can be found without looking. */
const Audit: FC = () => {
  const frame = useCurrentFrame();
  useEffect(() => {
    const all = [...document.querySelectorAll<HTMLElement>('[data-t]')].map((e) => {
      const r = e.getBoundingClientRect();
      const s = getComputedStyle(e);
      return {tag: e.dataset.t, text: e.textContent, box: [r.left, r.top, r.right, r.bottom].map(Math.round), size: parseFloat(s.fontSize)};
    });
    console.log('AUDIT' + JSON.stringify({frame, all}));
  });
  return null;
};

const view = (t: Template): FC<Props> => {
  const T = COMPONENTS[t];
  return (props) => <Ready props={props}><T {...props} />{props.audit ? <Audit /> : null}</Ready>;
};
const templates = (['HookReveal', 'Collection', 'OfferBlast', 'Cinematic'] as Template[]).map((id) => ({id, component: view(id)}));

export const Root: FC = () => (
  <>
    {templates.map(({id, component}) => (
      <Composition key={id} id={id} component={component} width={1080} height={1920} fps={FPS} durationInFrames={270} defaultProps={empty}
        calculateMetadata={({props}) => ({durationInFrames: props.products.length ? DURATION[id](props) : 270})} />
    ))}
  </>
);
