// Small colour helpers. Text is always the more readable of dark and light on its background.
const parts = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

export const mix = (a: string, b: string, k: number) => {
  const [x, y] = [parts(a), parts(b)];
  return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, '0')).join('');
};
export const fade = (hex: string, k: number) => `rgba(${parts(hex).join(',')},${k})`;

const light = (hex: string) => {
  const [r, g, b] = parts(hex).map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
export const contrast = (a: string, b: string) => {
  const [hi, lo] = [light(a), light(b)].sort((p, q) => q - p);
  return (hi + 0.05) / (lo + 0.05);
};
export const DARK = '#1C1816';
export const LIGHT = '#FFFDFA';
export const inkOn = (bg: string) => (contrast(DARK, bg) > contrast(LIGHT, bg) ? DARK : LIGHT);
