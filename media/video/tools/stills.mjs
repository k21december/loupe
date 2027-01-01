// Render single moments of the film. usage: node tools/stills.mjs <out dir> <seconds>...
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import path from 'node:path';

const [out, ...times] = process.argv.slice(2);
const serveUrl = await bundle({entryPoint: path.resolve('src/index.jsx')});
const composition = await selectComposition({serveUrl, id: 'Loupe'});
for (const s of times) {
  await renderStill({serveUrl, composition, frame: Math.round(s * 30), output: path.join(out, `${s}.png`)});
}
