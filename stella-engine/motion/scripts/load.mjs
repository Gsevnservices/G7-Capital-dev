// Loads the TypeScript templates into plain Node, so tools use the very same code as the reels.
import {build} from 'esbuild';
import {dirname, join} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {mkdtempSync, rmSync} from 'node:fs';

export const here = join(dirname(fileURLToPath(import.meta.url)), '..');

export const loadTemplates = async () => {
  const dir = mkdtempSync(join(here, 'node_modules', '.stella-'));
  try {
    const outfile = join(dir, 'all.mjs');
    await build({
      stdin: {contents: "export * from './src/templates'; export * from './src/lib/product'; export * from './src/lib/timing';", resolveDir: here, loader: 'ts'},
      bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', packages: 'external',
      loader: {'.ttf': 'empty'}, outfile, logLevel: 'error',
    });
    return await import(pathToFileURL(outfile).href);
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
};
