const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(process.env.FAMILY_TEST_URL || 'http://127.0.0.1:8092/');
    await page.getByText('开启本地体验 →', { exact: true }).click();
    await page.locator('.loading-line').waitFor({state:'hidden'});
    await page.getByText('创建我的家庭', { exact: true }).click();
    await page.locator('.dish-card').first().waitFor();
    await page.locator('.nav-item').filter({hasText:'菜谱'}).click();
    if (await page.getByText('导入菜谱 JSON', {exact:true}).count()) throw new Error('Technical import entry should not appear in the cookbook');
    await page.screenshot({path:'/private/tmp/family-menu-clean.png',fullPage:true});
    await page.getByText('＋ 记录一道拿手菜', {exact:true}).click();
    await page.locator('.modal-heading').getByText('记录拿手菜', {exact:true}).waitFor();
    await page.getByText('菜品名称 *', {exact:true}).waitFor();
    await page.locator('.modal-panel .close').click();
    if(await page.locator('.dish-card .dish-actions').count())throw new Error('Actions should only be on the detail page');
    await page.locator('.dish-card').first().click();
    await page.getByText('编辑菜品', {exact:true}).click();
    await page.locator('.modal-heading').getByText('编辑菜谱', { exact: true }).waitFor();
    await page.locator('.modal-panel .close').click();
    await page.locator('.dish-action.remove').first().click();
    await page.getByText('会从家庭菜谱和未确定的候选菜单中移除，已确定的菜单保留记录。', { exact: true }).waitFor();
    await page.getByText('取消', { exact: true }).click();
    await page.getByText('我的', { exact: true }).click();
    if (await page.getByText('点击更换头像 · 自动居中裁剪', { exact: true }).count()) throw new Error('Avatar hint is still visible');
    await page.locator('.profile-avatar').click();
    await page.getByText('从相册选择', { exact: true }).waitFor();
    if (errors.length) throw new Error(errors.join('\n'));
    console.log('Detail-only edit/delete and avatar action sheet passed.');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
