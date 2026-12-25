import { readdir, readFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';

const EXPORT_PATTERNS = [
  /export\s+(?:async\s+)?function\s+([A-Za-z_$][\w$]*)/g,
  /export\s+class\s+([A-Za-z_$][\w$]*)/g,
  /export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)/g,
  /export\s*\{([^}]*)\}/g,
];

export function staticExports(source) {
  const names = new Set();
  for (const pattern of EXPORT_PATTERNS) {
    pattern.lastIndex = 0;
    let match;
    while ((match = pattern.exec(source))) {
      if (pattern.source.startsWith('export\\s*\\{')) {
        for (const piece of match[1].split(',')) {
          const trimmed = piece.trim();
          if (!trimmed) continue;
          const alias = trimmed.split(/\s+as\s+/);
          names.add((alias[1] ?? alias[0]).trim());
        }
      } else {
        names.add(match[1]);
      }
    }
  }
  if (/export\s+default\b/.test(source)) names.add('default');
  if (/export\s+\*\s+from/.test(source)) names.add('*');
  return names;
}

export function parseImports(source) {
  const out = [];
  const re = /import\s+([\s\S]*?)\s+from\s+['"]([^'"]+)['"]/g;
  let match;
  while ((match = re.exec(source))) {
    const clause = match[1].trim();
    const specifier = match[2];
    const named = [];
    let namespace = null;
    let defaultBinding = null;
    const braces = /\{([\s\S]*?)\}/.exec(clause);
    if (braces) {
      for (const piece of braces[1].split(',')) {
        const trimmed = piece.trim();
        if (!trimmed) continue;
        named.push(trimmed.split(/\s+as\s+/)[0].trim());
      }
    }
    const ns = /\*\s+as\s+([A-Za-z_$][\w$]*)/.exec(clause);
    if (ns) namespace = ns[1];
    const defaultMatch = /^([A-Za-z_$][\w$]*)\s*(?:,|$)/.exec(clause);
    if (defaultMatch && !clause.startsWith('{') && !clause.startsWith('*')) defaultBinding = defaultMatch[1];
    out.push({ clause, specifier, named, namespace, defaultBinding });
  }
  return out;
}

async function walk(dir, found = []) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === 'node_modules' || entry.name === '.git') continue;
      await walk(path, found);
    } else if (entry.name.endsWith('.js')) {
      found.push(path);
    }
  }
  return found;
}

export async function checkImports(root) {
  const files = [...(await walk(join(root, 'src'))), ...(await walk(join(root, 'tools')))];
  const sources = new Map();
  for (const file of files) sources.set(file, await readFile(file, 'utf8'));
  const problems = [];
  let edges = 0;
  for (const [file, source] of sources) {
    for (const imp of parseImports(source)) {
      if (!imp.specifier.startsWith('.')) continue;
      edges += 1;
      const target = resolve(dirname(file), imp.specifier);
      const targetSource = sources.get(target) ?? (await readFile(target, 'utf8').catch(() => null));
      if (targetSource === null) {
        problems.push({ file, specifier: imp.specifier, kind: 'missing-module', name: target });
        continue;
      }
      const exported = staticExports(targetSource);
      if (exported.has('*')) continue;
      for (const name of imp.named) {
        if (!exported.has(name)) {
          problems.push({ file, specifier: imp.specifier, kind: 'missing-export', name });
        }
      }
      if (imp.defaultBinding && !exported.has('default')) {
        problems.push({ file, specifier: imp.specifier, kind: 'missing-default', name: imp.defaultBinding });
      }
    }
  }
  return { files: files.length, edges, problems };
}

const isMain = process.argv[1] && process.argv[1].endsWith('check-imports.js');
if (isMain) {
  const root = resolve(process.argv[2] ?? '.');
  const report = await checkImports(root);
  if (report.problems.length) {
    console.error(`import check failed: ${report.problems.length} problem(s) across ${report.edges} edges`);
    for (const p of report.problems) {
      const where = p.file.replace(`${root}/`, '');
      console.error(` - ${where} -> ${p.specifier}: ${p.kind} ${p.name}`);
    }
    process.exit(1);
  }
  console.log(`import check ok: ${report.files} modules, ${report.edges} relative imports resolved`);
}
