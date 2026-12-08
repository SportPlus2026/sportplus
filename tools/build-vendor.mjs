// Crea app/vendor/firebase.js: la libreria Firebase in un unico file,
// servita dal nostro sito (nessuna dipendenza da CDN esterni).
import { build } from 'esbuild';
await build({
  entryPoints: [new URL('./firebase-entry.js', import.meta.url).pathname],
  bundle: true, format: 'esm', minify: true, target: 'es2020',
  outfile: new URL('../app/vendor/firebase.js', import.meta.url).pathname,
  legalComments: 'eof'
});
console.log('app/vendor/firebase.js creato');
