const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');
const manifest = require('node:fs').readFileSync(path.join(root, 'public/manifest.webmanifest'), 'utf8');
const m = JSON.parse(manifest);
assert.equal(m.id, '/');
assert.equal(m.start_url, '/');
assert.equal(m.scope, '/');
assert.equal(m.display, 'standalone');
assert.equal(m.prefer_related_applications, false);
for (const size of [192, 512]) {
  const icon = m.icons.find(i => i.sizes === size+'x'+size);
  assert.ok(icon && icon.purpose.includes('maskable'));
  const png = fs.readFileSync(path.join(root, 'public', icon.src));
  assert.equal(png.readUInt32BE(16), size);
  assert.equal(png.readUInt32BE(20), size);
}
const angular = require('../angular.json');
assert.ok(angular.projects.studio.architect.build.options.assets.some(a => a.input === 'public' && a.output === '/'));
assert.ok(fs.readFileSync(path.join(root, 'src/index.html'), 'utf8').includes('rel="manifest" href="/manifest.webmanifest"'));

async function workerTest() {
  const listeners = {};
  const calls = [];
  let server = '4.54.0', offline = false;
  vm.runInNewContext(fs.readFileSync(path.join(root, 'public/studio-worker.js'), 'utf8'), {
    self: {location: {origin: 'https://studio.test'}, addEventListener: (name, fn) => listeners[name] = fn,
      skipWaiting: async () => {}, clients: {claim: async () => {}}},
    URL, Response,
    fetch: async (req, opts) => {
      calls.push({req, opts});
      if (offline) throw Error('server offline');
      return new Response(server, {status: server === 'unavailable' ? 503 : 200});
    }
  });
  const navigate = (url, method = 'GET', mode = 'navigate') => {
    let result;
    listeners.fetch({request: {url, method, mode}, respondWith: p => result = p});
    return result;
  };
  for (const [url, method, mode] of [
    ['/api/health', 'GET', 'navigate'], ['/api/session', 'GET', 'cors'], ['/api/decks', 'POST', 'cors'],
    ['/healthz', 'GET', 'navigate'], ['/main-ABC.js', 'GET', 'cors'], ['/icons/icon-192.png', 'GET', 'no-cors']
  ]) assert.equal(navigate('https://studio.test'+url, method, mode), undefined);
  assert.equal(navigate('https://elsewhere.test/'), undefined);
  assert.equal(calls.length, 0);
  assert.equal(await (await navigate('https://studio.test/dashboard')).text(), '4.54.0');
  assert.equal(calls[0].opts.cache, 'no-store');
  // Simulate daemon rolling back to a release which never had a worker.
  server = '4.53.0';
  assert.equal(await (await navigate('https://studio.test/decks/mine')).text(), '4.53.0');
  server = 'unavailable';
  assert.equal((await navigate('https://studio.test/')).status, 503);
  offline = true;
  const fallback = await navigate('https://studio.test/life-counter');
  assert.equal(fallback.status, 503);
  assert.equal(fallback.headers.get('Cache-Control'), 'no-store');
  assert.match(await fallback.text(), /Server non raggiungibile/);
  offline = false;
  server = '4.54.0';
  assert.equal(await (await navigate('https://studio.test/')).text(), '4.54.0');
  console.log('PWA manifest, icons, uncached navigation, API bypass, failure and rollback passed.');
}
workerTest().catch(error => { console.error(error); process.exitCode = 1; });
