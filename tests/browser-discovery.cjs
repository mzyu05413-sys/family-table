const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try {
  const context=await browser.newContext({viewport:{width:390,height:844}});
  const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.env.FAMILY_TEST_URL||'http://127.0.0.1:8093');
  await page.getByText('开启本地体验 →',{exact:true}).click();
  await page.getByText('创建我的家庭',{exact:true}).waitFor();
  await page.locator('.loading-line').waitFor({state:'hidden'});
  await page.getByText('创建我的家庭',{exact:true}).click();
  await page.locator('.daily-meal-card').first().waitFor();
  await page.locator('.loading-line').waitFor({state:'hidden'});
  await page.locator('.nav-item').filter({hasText:'菜谱'}).click();
  await page.locator('.discover-entry').click();
  await page.locator('.discovery-card').first().waitFor({timeout:10000}).catch(async e=>{console.log(await page.locator('body').innerText());await page.screenshot({path:'/private/tmp/discovery-error.png'});throw e;});
  assert.equal(await page.locator('.discovery-card').count(),16);
  await page.getByText('食材搭配',{exact:true}).click();
  await page.locator('.ingredient-chip').getByText('西红柿',{exact:true}).click();
  await page.locator('.ingredient-chip').getByText('鸡蛋',{exact:true}).click();
  assert.equal(await page.locator('.discovery-card').count(),2);
  await page.locator('.discovery-card').filter({hasText:'番茄炒蛋'}).getByText('查看食材与做法',{exact:false}).click();
  await page.getByText('一起动手做',{exact:true}).waitFor();
  await page.locator('.ingredient-chip').getByText('鲈鱼',{exact:true}).click();
  await page.getByText('这些食材暂时还没凑成一道菜',{exact:true}).waitFor();
  await page.getByText('清空筛选',{exact:true}).last().click();
  await page.locator('.discovery input').fill('番茄');assert.equal(await page.locator('.discovery-card').count(),2);
  await page.locator('.discovery input').fill('黄瓜');
  const cucumber=page.locator('.discovery-card').filter({hasText:'黄瓜炒鸡蛋'});
  await cucumber.locator('.recipe-import').click();await cucumber.getByText('✓ 已在我家',{exact:true}).waitFor();
  assert.equal(await cucumber.locator('.recipe-import').getAttribute('disabled'),'true');
  await page.locator('.discovery input').fill('');
  for(const width of [320,390,430]){await page.setViewportSize({width,height:844});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);}
  await page.getByText('逛逛菜谱',{exact:true}).click();
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:'/private/tmp/family-discovery.png',fullPage:true});
  await page.locator('.back').click();
  await page.locator('.search-box input').fill('黄瓜');await page.locator('.dish-card').filter({hasText:'黄瓜炒鸡蛋'}).waitFor();
  await page.reload();await page.locator('.nav-item').filter({hasText:'菜谱'}).click();
  await page.locator('.search-box input').fill('黄瓜');await page.locator('.dish-card').filter({hasText:'黄瓜炒鸡蛋'}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('PASS: discovery, combined ingredients, alias search, empty/reset, steps, import persistence, back navigation and 320/390/430px layouts.');
 } finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
