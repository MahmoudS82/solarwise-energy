import {readFileSync, realpathSync} from 'node:fs';
import {resolve, relative, isAbsolute} from 'node:path';
import {createHash} from 'node:crypto';

export function demoAssets(root) {
  const directory = realpathSync(resolve(root, 'demo-data/demo'));
  const manifestBytes = readFileSync(resolve(directory, 'manifest.json'));
  const manifest = JSON.parse(manifestBytes);
  if (manifest.schema_version !== 1 || manifest.mode !== 'precomputed_demo' ||
      !['S0','S1','S2','S3'].every(id => manifest.scenarios.some(s => s.id === id))) {
    throw new Error('Missing or unsupported verified demo manifest. Run the Python demo exporter.');
  }
  const assets = [{name:'demo/manifest.json', bytes:manifestBytes}];
  for (const [name, hash] of Object.entries(manifest.files)) {
    if (!/^(overview\/[A-Za-z0-9_-]+\/2019-\d\d|economics\/[A-Za-z0-9_-]+|comparisons|verification)\.json$/.test(name)) {
      throw new Error(`Unapproved demo file path: ${name}`);
    }
    const path = realpathSync(resolve(directory, name));
    const fromRoot = relative(directory, path);
    if (fromRoot.startsWith('..') || isAbsolute(fromRoot)) throw new Error('Demo files must remain inside the approved export');
    const bytes = readFileSync(path);
    if (createHash('sha256').update(bytes).digest('hex') !== hash) throw new Error(`Demo export hash mismatch: ${name}`);
    JSON.parse(bytes); // Fail before publishing truncated/invalid JSON.
    assets.push({name:`demo/${name}`,bytes});
  }
  const verification = JSON.parse(assets.find(a=>a.name==='demo/verification.json').bytes);
  if (!verification.passed || verification.protected_comparisons !== 175913) throw new Error('Demo export verification is missing');
  for (const scenario of manifest.scenarios) {
    for (let month=1; month<=12; month++) {
      if (!manifest.files[`overview/${scenario.id}/2019-${String(month).padStart(2,'0')}.json`]) throw new Error('Demo month missing');
    }
    if (!manifest.files[`economics/${scenario.id}.json`]) throw new Error('Demo economics missing');
  }
  return assets;
}
