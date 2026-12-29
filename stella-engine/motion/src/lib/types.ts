// The shape of job.json, written by engine/motion.py. Everything on screen comes from here.
export type Template = 'HookReveal' | 'Collection' | 'OfferBlast';

export type Product = {
  name: string;
  price: string;
  src: string;                    // cut-out, original pixels (PNG with see-through background)
  shadow: string;                 // blurred silhouette, drawn behind the product
  shadowMargin: number;           // spare space around that silhouette, in product pixels
  w: number;                      // size of the cut-out, including `pad` spare pixels per side
  h: number;
  pad: number;
  base: [number, number];         // left and right edge of the part that touches the ground
  sharp: Record<string, string>;  // scale -> the same pixels already resized to that scale
};

export type Props = {
  shop: {name: string; city: string; handle: string; accent: string; accent2: string};
  style: {
    bg: [string, string];
    glow: string;
    surface: 'plinth' | 'table' | 'wall';
    surfaceTop: string;
    surfaceSide: string;
    shadow: string;
    pattern: 'rings' | 'stripes' | 'rays' | 'lights';
    sticker: 'scallop' | 'tag' | 'burst' | 'seal';
  };
  text: {hook: string; title: string; order: string; offer: string; oldPrice: string; newPrice: string};
  festival: string;
  products: Product[];
  beats: number[];                // seconds, empty without music
  music: string;                  // file name, empty without music
  musicStart: number;             // seconds to skip at the start of the track
  audit?: boolean;                // tests only: report where every text is
};
