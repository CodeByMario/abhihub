const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { JSDOM, VirtualConsole } = require('jsdom');
const guide = fs.readFileSync('static/js/first-visit-guide.js', 'utf8');
const live = fs.readFileSync('static/js/first-visit-live.js', 'utf8');
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
async function setup(url, options = {}) {
  const dom = new JSDOM(`<meta name="csrf-token" content="test">
    <dialog id="firstVisitGuide" data-endpoint="/api/first-visit-guide" data-subjects='["Data Structures"]'
      data-study="/study-kit" data-upload="/upload" data-channel="/channel/studio">
      <span id="visitGuideProgress"></span><progress id="visitGuideBar"></progress>
      <button id="visitGuideSkip"></button><div id="visitGuideBody"></div>
      <p id="visitGuideError" hidden></p><button id="visitGuideBack"></button>
      <button id="visitGuideNext"></button><button id="visitGuideLater" hidden></button>
    </dialog><div id="abhiSearchDrawer"><input id="sdQuery"></div>
    <section id="resViewer"><button id="resReadBtn">Read</button></section>`, {
    url, runScripts: 'outside-only', virtualConsole: new VirtualConsole()
  });
  const w = dom.window, requests = [];
  w.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  w.HTMLDialogElement.prototype.close = function () { this.open = false; };
  w.fetch = async (url, init) => {
    requests.push({ url, init });
    return { ok: true, json: async () => ({ success: true, progress: { guide_status: options.status } }) };
  };
  if (options.storage) w.sessionStorage.setItem('abhihub_live_guide_v1', options.storage);
  if (options.search) {
    w.AbhiHubGuideSearch = {
      open() { w.searchOpened = true; },
      type(q) { w.document.getElementById('sdQuery').value = q; },
      candidate(q) { return q === 'Data Structures' ? { title: 'Real paper', url: '/resources/example' } : null; },
      openCandidate(q) {
        w.openedQuery = q;
        w.dispatchEvent(new w.CustomEvent('abhihub:document-opening', { detail: { url: '/resources/example' } }));
        return true;
      }
    };
  }
  w.eval(live);
  w.eval(guide);
  await wait(20);
  return { dom, w, requests, get: id => w.document.getElementById('visitGuide' + id) };
}
test('normal visits and completed guides stay closed', async () => {
  for (const [query, status] of [['', null], ['?welcome=1', 'completed'], ['?welcome=1', 'skipped']]) {
    const { dom, w } = await setup('https://example.test/home' + query, { status });
    assert.equal(w.document.querySelector('dialog').open, false);
    assert.equal(w.location.search, '');
    dom.window.close();
  }
});
test('Next opens, types and opens a real search result, then resumes in the reader', async () => {
  const { dom, w, get } = await setup('https://example.test/home?welcome=1&other=keep', { search: true });
  w.document.querySelector('.visit-guide-choice').click();
  get('Next').click();
  assert.equal(w.searchOpened, true);
  assert.equal(w.document.querySelector('dialog').open, false);
  await wait(3200);
  assert.equal(w.openedQuery, 'Data Structures');
  const saved = w.sessionStorage.getItem('abhihub_live_guide_v1');
  assert.equal(JSON.parse(saved).target, '/resources/example');
  dom.window.close();
  const reader = await setup('https://example.test/resources/example', { storage: saved });
  assert.match(reader.w.document.getElementById('abhihubLiveGuide').textContent, /Paper opened/);
  reader.w.document.querySelector('.abhihub-live-next').click();
  await wait(10);
  assert.equal(JSON.parse(reader.requests.at(-1).init.body).status, 'completed');
  assert.equal(reader.w.sessionStorage.getItem('abhihub_live_guide_v1'), null);
  reader.dom.window.close();
});
test('skip saves the selected path', async () => {
  const { dom, w, requests, get } = await setup('https://example.test/home?tour=1', { status: 'completed' });
  w.document.querySelectorAll('.visit-guide-choice')[2].click();
  get('Skip').click();
  await wait(10);
  assert.deepEqual(JSON.parse(requests.at(-1).init.body), { status: 'skipped', path: 'share' });
  dom.window.close();
});
test('missing search integration stays in the guide', async () => {
  const { dom, w, get } = await setup('https://example.test/home?welcome=1');
  w.document.querySelector('.visit-guide-choice').click();
  get('Next').click();
  assert.equal(w.document.querySelector('dialog').open, true);
  assert.equal(get('Error').hidden, false);
  dom.window.close();
});
