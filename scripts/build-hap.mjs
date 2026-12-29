// Builds the five apps and stages their static dists into the embedded HAP
// resource directory configured in scripts/stage.json. The ArkWeb shell
// (harmony/) then serves them from its loopback HTTP server.
// Run: npm run harmony:build
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const apps = ['documents', 'spreadsheet', 'presentation', 'pdf', 'pm'];
const { targetDir } = JSON.parse(readFileSync(join(root, 'scripts', 'stage.json'), 'utf8'));
const target = join(root, targetDir);

// Build all five apps first (reuse build-all: env baking, gzip, guards).
const build = spawnSync('node', [join(root, 'scripts', 'build-all.mjs')], {
    stdio: 'inherit',
    env: process.env,
    shell: process.platform === 'win32',
});
if (build.status !== 0) {
    console.error('[stage] app build failed');
    process.exit(1);
}

rmSync(target, { recursive: true, force: true });
mkdirSync(target, { recursive: true });

for (const app of apps) {
    const dist = join(root, 'apps', app, 'dist');
    if (!existsSync(join(dist, 'index.html'))) {
        console.error(`[stage] ${app}: no dist/index.html`);
        process.exit(1);
    }
    cpSync(dist, join(target, app), { recursive: true });
    console.log(`[stage] ${app} -> ${targetDir}/${app}`);
}

const summary = {
    generatedAt: new Date().toISOString(),
    apps: apps.map((app) => {
        const m = JSON.parse(readFileSync(join(root, 'apps', app, 'web', 'manifest.json'), 'utf8'));
        return { app, id: m.id, name: m.name, entry: `${app}/index.html` };
    }),
};
console.log(JSON.stringify(summary, null, 2));
console.log('[stage] complete');
