// Serve the output of site/build.sh over loopback. Requires playwright-core and Chrome.
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    for (const width of [1440, 1024, 961, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 844 }, reducedMotion: 'reduce' });
      page.setDefaultTimeout(5000);
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(process.argv[2] + '#workbench');
      const app = page.frameLocator('#analysis iframe');
      const graph = page.frameLocator('#graph iframe');
      const overflow = root => root.locator('html').evaluate(el => el.scrollWidth - el.clientWidth);
      const font = selector => page.locator(selector).first().evaluate(el => {
        const { fontSize, fontWeight } = getComputedStyle(el);
        return [fontSize, fontWeight];
      });
      assert.deepEqual(await font('.brand'), ['20px', '750']);
      assert.deepEqual(await font('.locale-btn'), ['12px', '600']);
      assert.deepEqual(await font('[role=tab]'), ['14.4px', '600']);
      assert.deepEqual(await font('.hero-lead'), ['15.68px', '400']);
      assert.deepEqual(await page.locator('.legend strong').evaluateAll(items => items.map(item => {
        const style = getComputedStyle(item);
        return [style.fontSize, style.lineHeight, style.fontWeight];
      })), Array(3).fill(['16px', '22.4px', '700']));
      assert.deepEqual(await font('.cap-card h3'), ['16px', '700']);
      assert.deepEqual(await font('.nav-demo'), ['14px', '600']);
      assert.deepEqual(await font('#copy-quickstart'), ['14px', '600']);
      assert.deepEqual(await font('.preview-note'), ['12px', '400']);
      assert.deepEqual(await font('body'), ['14px', '400']);
      assert.equal(await page.locator('.brand img').evaluate(el => el.offsetWidth), 34);
      assert.equal(await page.locator('.container').first().evaluate(el => el.offsetWidth), Math.min(width - 48, 1280));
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
      await page.locator('[data-locale="zh-TW"]').click();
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
