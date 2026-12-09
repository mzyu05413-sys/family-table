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
      await route.fulfill({json:{temperature:9,code:3,is_day:true,observed_at:'2026-12-09T16:30',source:'Open-Meteo',city:'上海市',location_source:'Photon / OpenStreetMap'}});
    });
    await page.goto(process.env.FAMILY_TEST_URL || 'http://127.0.0.1:8092');
    await page.getByText('开启本地体验 →',{exact:true}).click();
    await page.locator('.loading-line').waitFor({state:'hidden'});
    await page.getByText('创建我的家庭',{exact:true}).click();
    await page.locator('.weather-badge').click();
    await page.getByText('☁ 阴 9°C',{exact:true}).waitFor();
    await page.locator('.weather-city').getByText('上海',{exact:true}).waitFor();
    await page.locator('.weather-badge').click();await page.getByText('上海市 · 附近天气',{exact:true}).waitFor();await page.getByText('关闭',{exact:true}).click();
    for (const width of [320,390,430,1280]) {
      await page.setViewportSize({width,height:900});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth > innerWidth),false,`overflow at ${width}`);
      const cards=await page.locator('.daily-meal-card').all();const left=await cards[0].boundingBox(),right=await cards[1].boundingBox();assert(Math.abs(left.y-right.y)<2,'meal cards should be side by side');
      const badge=await page.locator('.weather-badge').boundingBox(),title=await page.locator('.greeting-title').boundingBox();assert(badge.x>=title.x+title.width,'weather must stay beside greeting');
      await page.screenshot({path:`/private/tmp/family-home-refined-${width}.png`,fullPage:true});
    }
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.locator('.family-pill .icon-home').count(),1);
    assert.equal(await page.locator('.bottom-nav .app-icon').count(),5);
    await page.locator('.family-pill').click();await page.getByText('＋ 邀请家人，一起好好吃饭',{exact:true}).waitFor();await page.locator('.back').click();
    await page.screenshot({path:'/private/tmp/family-weather.png',fullPage:true});
    await page.reload();
    await page.getByText('☁ 阴 9°C',{exact:true}).waitFor();assert.equal(calls,1);
    // A missing city must display a neutral label, not a guessed location.
    await page.unroute('**/api/weather/current');
    await page.route('**/api/weather/current',r=>r.fulfill({json:{temperature:9,code:3,is_day:true,observed_at:'2026-12-09T16:30',source:'Open-Meteo',city:''}}));
    await page.evaluate(()=>localStorage.removeItem('nearby-weather'));await page.reload();await page.locator('.weather-city').getByText('附近',{exact:true}).waitFor();
    await page.evaluate(()=>{localStorage.removeItem('nearby-weather');localStorage.removeItem('nearby-weather-enabled');});
    await page.addInitScript(()=>{navigator.geolocation.getCurrentPosition=(_,fail)=>fail({code:1});});
    await page.reload();
    await page.locator('.weather-badge').click();
    await page.getByText('天气未获取 · 重试',{exact:true}).waitFor();
    assert.equal(calls,1);
    await page.locator('.nav-item').filter({hasText:'菜谱'}).click();
    await page.locator('.dish-card').first().waitFor();
    assert.deepEqual(errors,[]);
    console.log('PASS: city/weather, detail attribution, cache, city fallback, denied permission, family entry, responsive homepage at 320/390/430/1280px and cookbook.');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exit(1)});
