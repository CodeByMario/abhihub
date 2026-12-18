import { transform } from 'esbuild';
import { createHash } from 'node:crypto';
import { readFile, writeFile, mkdir, readdir, unlink } from 'node:fs/promises';

const entries = {
  'core.min.js': [
    'static/js/inline-handler-compat.js',
    'static/js/utils/typeahead.js',
    'static/js/abhihub-select.js',
    'static/js/push-notifications.js',
    'static/js/bridge.js',
    'static/js/gesture-controller.js',
    'static/js/overlay-manager.js',
    'static/js/access-gates.js',
    'static/js/idb-sync-store.js',
    'static/js/site-protection.js',
    'static/js/feature_tracker.js'
  ],
  'premium-search.min.js': ['static/premium/js/script.js']
};

const outputDir = 'static/js/bundles';
await mkdir(outputDir, { recursive: true });
const manifest = {};
const generatedFiles = new Set(['manifest.json']);
for (const [outputName, inputFiles] of Object.entries(entries)) {
  const compiled = [];
  for (const inputFile of inputFiles) {
    const source = await readFile(inputFile, 'utf8');
    const result = await transform(source, {
      minify: true,
      target: 'es2020',
      legalComments: 'none'
    });
    compiled.push(result.code);
  }
  const output = Buffer.from(compiled.join('\n;\n'));
  const hash = createHash('sha256').update(output).digest('hex').slice(0, 12);
  const filename = outputName.replace('.min.js', `.${hash}.min.js`);
  await writeFile(`${outputDir}/${filename}`, output);
  await writeFile(`${outputDir}/${outputName}`, output);
  generatedFiles.add(filename);
  generatedFiles.add(outputName);
  manifest[outputName.replace('.min.js', '')] = { path: `/static/js/bundles/${filename}`, stablePath: `/static/js/bundles/${outputName}`, hash };
  if (outputName === 'premium-search.min.js') manifest.premiumSearch = `/static/js/bundles/${filename}`;
}
await writeFile(`${outputDir}/manifest.json`, `${JSON.stringify(manifest, null, 2)}\n`);
for (const filename of await readdir(outputDir)) {
  if (filename.endsWith('.min.js') && !generatedFiles.has(filename)) {
    await unlink(`${outputDir}/${filename}`);
  }
}
console.log(`Built ${Object.keys(entries).length} hashed JavaScript bundles.`);
