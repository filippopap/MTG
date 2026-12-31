const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const app = path.resolve(__dirname, '../src/app');
function files(dir) {
  return fs.readdirSync(dir, {withFileTypes:true}).flatMap(d => d.isDirectory() ? files(path.join(dir,d.name)) : [path.join(dir,d.name)]);
}
let componentCount = 0;
const selectors = new Set();
for (const file of files(app).filter(f => f.endsWith('.ts'))) {
  const relative = path.relative(app, file).split(path.sep).join('/');
  const source = ts.createSourceFile(file, fs.readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true);
  let components = 0;
  for (const statement of source.statements) {
    if (ts.isImportDeclaration(statement)) {
      const imported = statement.moduleSpecifier.text;
      if (relative.startsWith('core/') || relative.startsWith('shared/')) {
        assert.ok(!imported.startsWith('@features/') && !imported.startsWith('@layout/'), 'Forbidden feature dependency: '+relative);
      }
    }
    if (!ts.isClassDeclaration(statement)) continue;
    for (const decorator of ts.getDecorators(statement) || []) {
      if (decorator.expression.expression?.text !== 'Component') continue;
      components++; componentCount++;
      const meta = decorator.expression.arguments[0];
      const prop = key => meta.properties.find(p => p.name?.text === key)?.initializer;
      assert.ok(prop('standalone')?.kind === ts.SyntaxKind.TrueKeyword, relative+' is not standalone');
      const selector = prop('selector').text;
      assert.ok(!selectors.has(selector), 'Duplicate selector '+selector);
      selectors.add(selector);
      assert.equal(prop('template'), undefined, relative+' has inline HTML');
      assert.ok(fs.existsSync(path.resolve(path.dirname(file),prop('templateUrl').text)), relative+' missing HTML template');
    }
  }
  if (components) {
    assert.equal(components, 1, relative+' has multiple components');
    assert.ok(relative.endsWith('.component.ts'), relative+' has nonstandard component filename');
  }
}
assert.ok(componentCount >= 35, 'Unexpected component count');
const pkg = require('../package.json');
const lock = require('../package-lock.json');
const backend = fs.readFileSync(path.resolve(__dirname,'../../core/version.py'),'utf8').match(/VERSION\s*=\s*"([^"]+)"/)[1];
const fallback = fs.readFileSync(path.join(app,'core/config/version.ts'),'utf8').match(/VERSION\s*=\s*"([^"]+)"/)[1];
assert.equal(pkg.version, backend);
assert.equal(lock.version, backend);
assert.equal(lock.packages[''].version, backend);
assert.equal(fallback, backend);
console.log(componentCount+' standalone components: unique selectors, external templates, valid layers, aligned versions.');
