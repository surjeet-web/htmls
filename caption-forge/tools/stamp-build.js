import { readdir, readFile, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';

const ARGS = process.argv.slice(2);
const VERIFY = ARGS.includes('--verify');
const ROOT = resolve(ARGS.find((a) => !a.startsWith('--')) ?? '.');

async function walk(dir, found = []) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) await walk(path, found);
    else if (entry.name.endsWith('.js') && !path.endsWith('build.js')) found.push(path);
  }
  return found;
}

const files = (await walk(join(ROOT, 'src'))).sort();
let h = 2166136261 >>> 0;
for (const file of files) {
  const source = await readFile(file, 'utf8');
  const rel = file.slice(ROOT.length + 1);
  for (const ch of rel) {
    h ^= ch.charCodeAt(0);
    h = Math.imul(h, 16777619);
  }
  for (let i = 0; i < source.length; i += 1) {
    h ^= source.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
}
const build = (h >>> 0).toString(16).padStart(8, '0');

const buildPath = join(ROOT, 'src/app/build.js');
const indexPath = join(ROOT, 'index.html');
const expectedFile = `export const BUILD = '${build}';\nexport const FILES = ${files.length};\nexport const STAMPED = true;\n`;
const index = await readFile(indexPath, 'utf8');
const expectedIndex = index.replace(/src="src\/app\/main\.js(\?v=[^"]*)?"/, `src="src/app/main.js?v=${build}"`);

if (VERIFY) {
  const currentFile = await readFile(buildPath, 'utf8').catch(() => '');
  const problems = [];
  if (currentFile !== expectedFile) problems.push(`src/app/build.js is stale (expected ${build})`);
  if (index !== expectedIndex) problems.push(`index.html entry query is stale (expected ?v=${build})`);
  if (problems.length) {
    console.error(problems.join('\n'));
    console.error('run: node tools/stamp-build.js');
    process.exit(1);
  }
  console.log(`build stamp ok: ${build} across ${files.length} modules`);
} else {
  await writeFile(buildPath, expectedFile);
  await writeFile(indexPath, expectedIndex);
  console.log(`stamped build ${build} across ${files.length} modules`);
}
