const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844}});
  await context.addInitScript(()=>{Object.defineProperty(window,'isSecureContext',{value:false});navigator.geolocation.getCurrentPosition=()=>{throw new Error('HTTP must not request geolocation');};});
  const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/api/weather/cities?*',r=>r.fulfill({json:[{name:'杭州',region:'中国 · 浙江',latitude:30.29,longitude:120.16}]}));
  let requests=0;
  await page.route('**/api/weather/current',r=>{requests++;assert.equal(r.request().postDataJSON().city,'杭州');return r.fulfill({json:{city:'杭州',temperature:12,code:3,is_day:true,observed_at:'2026-12-10T12:00',source:'Open-Meteo',location_source:'手动选择城市'}});});
  await page.goto(process.env.FAMILY_TEST_URL||'http://127.0.0.1:8094');
  await page.getByText('开启本地体验 →',{exact:true}).click();await page.getByText('创建我的家庭',{exact:true}).waitFor();await page.locator('.loading-line').waitFor({state:'hidden'});
  await page.getByText('创建我的家庭',{exact:true}).click();await page.locator('.daily-meal-card').first().waitFor();await page.locator('.loading-line').waitFor({state:'hidden'});
  await page.getByText('☁ 选城市看天气',{exact:true}).waitFor();await page.locator('.weather-badge').click();
  await page.getByText('取消',{exact:true}).click();assert.equal(requests,0);
  await page.locator('.weather-badge').click();await page.getByPlaceholder('输入城市名，如杭州或 Hangzhou').fill('杭州');await page.getByText('查找城市',{exact:true}).click();
  await page.getByText('杭州（中国 · 浙江）',{exact:true}).click();await page.locator('.weather-city').getByText('杭州',{exact:true}).waitFor();
  await page.locator('.weather-badge').click();await page.getByText(/非实时定位/).waitFor();await page.getByText('关闭',{exact:true}).click();
  await page.reload();await page.locator('.weather-city').getByText('杭州',{exact:true}).waitFor();assert.equal(requests,1);
  await page.screenshot({path:'/private/tmp/family-http-weather.png'});
  assert.deepEqual(errors,[]);console.log('PASS: HTTP manual city selection, cancel, weather, attribution and reload cache; no geolocation requested.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
