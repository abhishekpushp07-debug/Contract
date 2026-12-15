import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';

// Lets a Node test render the site's own components: extensionless imports, JSX, and CSS modules.
const css = 'contract-test:css-module';
export async function resolve(specifier, context, next) {
  if (specifier.endsWith('.css')) return { url: css, shortCircuit: true };
  if (/^\.\.?\//.test(specifier) && !/\.(m?[jt]sx?|json)$/.test(specifier)) {
    for (const suffix of ['.tsx', '.ts', '/index.tsx', '/index.ts']) {
      try { return await next(specifier + suffix, context); } catch { /* try the next suffix */ }
    }
  }
  return next(specifier, context);
}

export async function load(url, context, next) {
  if (url === css) {
    return { format: 'module', shortCircuit: true, source: 'export default new Proxy({}, { get: (_, name) => String(name) });' };
  }
  if (url.endsWith('.tsx')) {
    const source = readFileSync(fileURLToPath(url), 'utf8');
    const { outputText } = ts.transpileModule(source, { compilerOptions: {
      jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
    return { format: 'module', shortCircuit: true, source: outputText };
  }
  return next(url, context);
}
