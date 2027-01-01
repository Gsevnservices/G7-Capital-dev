// The shape of job.json, written by engine/motion.py. Everything on screen comes from here.
export type Template = 'HookReveal' | 'Collection' | 'OfferBlast' | 'Cinematic';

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

/** Cinematic only: what engine/item.py measured from the product photo. */
export type Item = {
  shape: 'tall' | 'square' | 'wide' | 'flat';
  view: 'side' | 'slightly above' | 'top-down';
  base_y: number;                 // lowest point that touches the ground, in cut-out pixels
  usable_zoom: number;            // enlarging the photo more than this would look soft
  hook: {x: number; y: number; r: number} | null;   // a garment's hanger hangs from here
};

/** Cinematic only: the background and the shadow layer, written by engine/cinema.py. */
export type Scene = {
  src: string;                    // scene photo, matched to the product, `edge` pixels bigger on every side
  soft: string;                   // the same scene, strongly blurred
  travel: string;                 // how much each point follows the camera (red x 256 + green)
  edge: number;
  baseY: number;                  // the product's base stands here...
  surfaceY: number;               // ...and this is where the set's surface really is. boxes.mjs compares them
  tableEdgeY: number | null;      // far edge of the table, if there is one
  light: -1 | 1;                  // light from the left or the right
  top: string;                    // colour behind the headline
  shade: string;
  glow: string;
  under: {src: string; x: number; y: number; scale: number; w: number; h: number};   // in the product's own pixels
};

export type Props = {
  shop: {name: string; city: string; area: string; address: string; phone: string; whatsapp: string; handle: string; accent: string; accent2: string};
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
  text: {hook: string; title: string; order: string; offer: string; mrp: string};
  festival: string;
  products: Product[];
  beats: number[];                // seconds, empty without music
  music: string;                  // file name, empty without music
  musicStart: number;             // seconds to skip at the start of the track
  scene?: Scene;
  item?: Item;
  closeUps?: {x: number; y: number; zoom: number}[];   // centre of each close-up in the cut-out, and its scale. Empty = one slow push-in
  logo?: string;
  initials?: string;
  headline?: string;
  audit?: boolean;                // tests only: report where every text is
};
