// Serve the output of site/build.sh over loopback. Requires playwright-core and Chrome.
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { chromium } = require('playwright-core');

async function checkTypography(page) {
  const styles = await page.evaluate(() => {
    const elements = selector => [...document.querySelectorAll(selector)];
    const body = getComputedStyle(document.body);
    const labels = elements('.frame-brand, .frame-links a, .frame-actions a, [data-locale]');
    return {
      family: body.fontFamily,
      conflicts: elements('html, body, .frame-bar *, button, input, select, textarea').filter(el => {
        const s = getComputedStyle(el);
        return s.webkitFontSmoothing !== 'auto' || s.textRendering !== 'auto' ||
          s.fontSynthesis !== 'weight style small-caps' || s.fontVariantNumeric !== 'normal' ||
          (el !== document.documentElement && s.fontFamily !== body.fontFamily);
      }).map(el => el.outerHTML.slice(0, 100)),
      labels: labels.map(el => {
        const s = getComputedStyle(el);
        return [s.fontSize, s.fontWeight, s.lineHeight, s.letterSpacing, el.offsetHeight];
      }),
      icons: elements('.frame-links a, .frame-actions a').map(el => {
        const icon = el.firstElementChild;
        const s = getComputedStyle(icon);
        return [el.querySelectorAll('svg').length, icon.localName, s.width, s.height, s.margin];
      }),
    };
  });
  assert.equal(styles.family, 'Inter, "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif');
  assert.deepEqual(styles.conflicts, []);
  assert.deepEqual(styles.labels, [
    ['20px', '700', '32px', '-0.5px', 34],
    ...Array(4).fill(['14px', '600', '22.4px', 'normal', 40]),
    ...Array(2).fill(['12px', '600', '19.2px', 'normal', 30]),
    ...Array(2).fill(['14px', '600', '22.4px', 'normal', 36]),
  ]);
  assert.deepEqual(styles.icons, Array(6).fill([1, 'svg', '18px', '18px', '0px']));
}

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    for (const width of [1440, 1280, 1279, 1024, 901, 900, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 844 }, reducedMotion: 'reduce' });
      page.setDefaultTimeout(5000);
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(process.argv[2] + '#workbench');
      if (width === 1440) {
        const assets = await page.locator('link[rel=stylesheet], script[src]').evaluateAll(
          nodes => nodes.map(el => el.getAttribute('href') || el.getAttribute('src')));
        assert.deepEqual(assets.map(url => url.split('?')[0]), ['site.css', 'frame.css', 'site.js']);
        for (const url of assets) {
          const [name, version] = url.split('?v=');
          const original = await page.request.get(new URL(name, page.url()).href);
          if (name === 'site.css') {
            assert.doesNotMatch(await original.text(), /(?:font-smoothing|font-synthesis(?:-[\w-]+)?|text-rendering)\s*:/i);
          }
          assert.equal(version, createHash('sha256').update(await original.body()).digest('hex'));
        }
      }
      const app = page.frameLocator('#analysis iframe');
      const graph = page.frameLocator('#graph iframe');
      const overflow = root => root.locator('html').evaluate(el => el.scrollWidth - el.clientWidth);
      const font = selector => page.locator(selector).first().evaluate(el => {
        const { fontSize, fontWeight } = getComputedStyle(el);
        return [fontSize, fontWeight];
      });
      assert.deepEqual(await font('[role=tab]'), ['14.4px', '600']);
      assert.deepEqual(await font('.hero-lead'), ['15.68px', '400']);
      assert.deepEqual(await page.locator('.legend strong').evaluateAll(items => items.map(item => {
        const style = getComputedStyle(item);
        return [style.fontSize, style.lineHeight, style.fontWeight];
      })), Array(3).fill(['16px', '22.4px', '700']));
      assert.deepEqual(await font('.cap-card h3'), ['16px', '700']);
      assert.deepEqual(await font('#copy-quickstart'), ['14px', '600']);
      assert.deepEqual(await font('.preview-note'), ['12px', '400']);
      assert.deepEqual(await font('body'), ['14px', '400']);
      assert.equal(await page.locator('.frame-brand img').evaluate(el => el.offsetWidth), 34);
      const frameWidth = Math.min(width - 48, 1280);
      const left = (width - frameWidth) / 2;
      const frames = page.locator('header > .site-frame, main > section > .site-frame, footer > .site-frame');
      assert.deepEqual(await frames.evaluateAll(items => items.map(el => [el.offsetLeft, el.offsetWidth])),
        Array(7).fill([left, frameWidth]));
      assert.deepEqual(await page.locator('.frame-bar > *').evaluateAll(items => items.map(el => el.className)),
        ['frame-brand', 'frame-links', 'frame-actions', 'frame-toggle']);
      const visual = await page.locator('.hero-visual').boundingBox();
      assert.ok(Math.abs(visual.x + visual.width - left - frameWidth) < 1);
      assert.ok(Math.abs(visual.width - (width <= 900 ? frameWidth : (frameWidth - 48) * .45)) < 1);
      const toggle = page.locator('.frame-toggle');
      assert.equal(await toggle.isVisible(), width < 1280);
      if (width < 1280) {
        await toggle.click();
        await page.locator('.frame-actions .repo-link').waitFor();
        await page.locator('.frame-links a').first().waitFor();
        assert.equal(await overflow(page), 0);
      }
      await checkTypography(page);
      if (width < 1280) {
        await page.keyboard.press('Escape');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'nav-toggle');
        assert.equal(await page.locator('.frame-actions').isVisible(), false);
      }
      assert.equal(await overflow(page), 0, 'homepage ' + width);
      await app.locator('#run:enabled').waitFor();
      assert.equal(await overflow(app), 0, 'edit ' + width);
      await page.locator('#edit-tab').press('ArrowRight');
      await app.locator('#paths .path').first().waitFor();
      assert.equal(await page.evaluate(() => document.activeElement.id), 'report-tab');
      assert.equal(await overflow(app), 0, 'report ' + width);
      assert.deepEqual(await app.locator('#stats strong').allTextContents(), ['2', '2', '2', '4', '2', '1']);
      await app.locator('.source-link').first().click();
      await app.locator('#source').waitFor();
      await page.keyboard.press('Escape');
      await page.locator('#report-tab').press('End');
      await graph.locator('#inside').waitFor();
      assert.equal(await overflow(graph), 0, 'graph ' + width);
      await graph.locator('#inside').click();
      if (width < 1280) await toggle.click();
      await page.locator('[data-locale="zh-TW"]').click();
      await page.locator('html[lang="zh-TW"]').waitFor();
      if (width < 1280) {
        assert.equal(await toggle.getAttribute('aria-expanded'), 'false');
        await toggle.click();
      }
      await checkTypography(page);
      if (width < 1280) await page.keyboard.press('Escape');
      assert.equal(await page.locator('[aria-selected=true]').innerText(), '架構探索');
      assert.equal(await overflow(page), 0);
      await page.locator('#graph-tab').press('Home');
      await app.locator('.example').nth(1).click();
      await app.locator('#run').click();
      await app.locator('#report:not([hidden])').waitFor();
      assert.equal(await page.locator('[aria-selected=true]').innerText(), '影響報告');
      await page.goto(process.argv[2] + '#explorer');
      await graph.locator('#inside').waitFor();
      assert.match(await graph.locator('#inside').innerText(), /收合內部方法/);
      await page.locator('#graph-tab').press('ArrowLeft');
      await app.locator('#path-query').fill('結帳確認');
      await app.locator('#paths .path').first().waitFor();
      await page.locator('#workbench a.primary').click();
      await page.locator('.top .brand').waitFor();
      await page.locator('#run').click();
      await page.locator('#paths .path').first().waitFor();
      assert.deepEqual(errors, []);
      console.log(width, 'OK');
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
