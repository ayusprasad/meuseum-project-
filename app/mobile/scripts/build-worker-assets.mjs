import { execSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// Workers Builds runs Wrangler directly on preview branches. The production
// build exports these files first. Local deploys always rebuild to avoid stale assets.
const mobile = new URL('../', import.meta.url);
const has = (name) => existsSync(new URL(name, mobile));
const assets = ['dist/index.html', 'dist/data/jsQR.js', 'dist/data/exhibits-index.json'];
if (!process.env.CI || !assets.every(has)) {
  const options = { cwd: fileURLToPath(mobile), stdio: 'inherit' };
  if (!has('node_modules/expo/package.json')) {
    execSync('npm install --no-package-lock --no-audit --no-fund', options);
  }
  execSync('npm run build:web -- --max-workers 2', options);
}
if (!assets.every(has)) throw new Error('Incomplete museum visitor export');
