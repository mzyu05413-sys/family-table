const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({headless:true,channel:'chrome'});
  try {
    const context=await browser.newContext({viewport:{width:390,height:844},permissions:['geolocation'],geolocation:{latitude:31.2,longitude:121.5}});
    const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
    let calls=0;
    await page.route('**/api/weather/current',async route=>{
      calls++; const data=route.request().postDataJSON();assert.equal(data.latitude,31.2);
      await route.fulfill({json:{temperature:9,code:3,is_day:true,observed_at:'2026-12-09T16:30',source:'Open-Meteo'}});
    });
    await page.goto('http://127.0.0.1:8092');
    await page.getByText('开启本地体验 →',{exact:true}).click();
    await page.getByText('创建我的家庭',{exact:true}).click();
    await page.locator('.weather-badge').click();
    await page.getByText('☁ 阴 9°C',{exact:true}).waitFor();
    await page.screenshot({path:'/private/tmp/family-weather.png',fullPage:true});
    await page.reload();
    await page.getByText('☁ 阴 9°C',{exact:true}).waitFor();assert.equal(calls,1);
    await page.evaluate(()=>{localStorage.removeItem('nearby-weather');localStorage.removeItem('nearby-weather-enabled');});
    await page.addInitScript(()=>{navigator.geolocation.getCurrentPosition=(_,fail)=>fail({code:1});});
    await page.reload();
    await page.locator('.weather-badge').click();
    await page.getByText('天气未获取 · 重试',{exact:true}).waitFor();
    assert.equal(calls,1);
    await page.locator('.nav-item').filter({hasText:'菜谱'}).click();
    await page.locator('.dish-card').first().waitFor();
    assert.deepEqual(errors,[]);
    console.log('PASS: location weather, temperature display, cache, denied permission and unaffected cookbook.');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exit(1)});
