// Lets TypeScript accept font files as imports.
declare module '*.ttf' {
  const url: string;
  export default url;
}
