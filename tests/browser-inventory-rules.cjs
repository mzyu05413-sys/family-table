const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.env.FAMILY_TEST_URL || 'http://127.0.0.1:8092';
const dateAt=n=>{const d=new Date();d.setDate(d.getDate()+n);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});let page;
 try{
  const context=await browser.newContext({viewport:{width:390,height:844}});page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base);
  await page.getByText('开启本地体验 →',{exact:true}).waitFor();assert.equal(await page.getByText('手机号',{exact:true}).count(),0);
  await page.route('**/api/auth/options',route=>route.fulfill({json:{phone_enabled:true,demo_enabled:true}}));
  await page.reload();await page.getByText('手机号',{exact:true}).waitFor();await page.getByText('验证码',{exact:true}).waitFor();
  await page.unroute('**/api/auth/options');await page.reload();await page.getByText('开启本地体验 →',{exact:true}).waitFor();assert.equal(await page.getByText('手机号',{exact:true}).count(),0);
  const login=page.waitForResponse(r=>r.url().endsWith('/auth/login')&&r.request().method()==='POST');await page.getByText('开启本地体验 →',{exact:true}).click();const user=await(await login).json();
  const api=async(path,method='GET',data)=>{const r=await context.request.fetch(base+'/api'+path,{method,data,headers:{Authorization:`Bearer ${user.token}`}});assert(r.ok(),await r.text());return r.json();};
  await api('/families','POST',{name:'批次验收',demo:false});
  for(const offset of [0,2,3,4,5,6,7,8,9,null,-1,-2])await api('/fridge','POST',{name:`测试食材${offset}`,quantity:1,unit:'个',expire_date:offset===null?null:dateAt(offset)});
  const nav=label=>page.locator('.nav-item').filter({hasText:label}).click();
  async function verifyCounts(total){
   await page.reload();await page.locator('.quick-grid').getByText(`共 ${total} 批 · 可用 10 批`,{exact:true}).waitFor();
   assert.match(await page.locator('.expiring-banner').innerText(),/3\s*批/);await page.locator('.expiring-banner').click();
   assert.equal(await page.locator('.category.active').innerText(),'临期');assert.equal(await page.locator('.fridge-row').count(),3);
   const stats=await page.locator('.stats-card').innerText();assert.match(stats,new RegExp(`${total}\\s*总批次`));assert.match(stats,/10\s*可用批次/);assert.match(stats,/3\s*即将过期/);assert.match(stats,/2\s*已经过期/);
   await page.locator('.category').getByText('可用',{exact:true}).click();assert.equal(await page.locator('.fridge-row').count(),10);
   await page.locator('.category').getByText('已过期',{exact:true}).click();assert.equal(await page.locator('.fridge-row').count(),2);
  }
  await verifyCounts(12);await api('/fridge','POST',{name:'用完的临期油',quantity:0,unit:'ml',expire_date:dateAt(2)});await verifyCounts(13);
  const oil=await api('/fridge','POST',{name:'食用油',quantity:15,unit:'ml',category:'调料',storage_type:'常温',expire_date:dateAt(2)});
  const dish=await api('/dishes','POST',{name:'清香小菜',ingredients:[{name:'食用油',quantity:15,unit:'ml'}]});
  await page.reload();await page.getByText(/可以消耗临期食用油/).waitFor();
  await api('/fridge/'+oil.id,'PUT',{...oil,quantity:0});await page.reload();await page.locator('.dish-card').waitFor();assert.equal(await page.getByText(/可以消耗临期食用油/).count(),0);
  await api('/fridge','POST',{name:'食用油',quantity:5,unit:'ml',category:'调料',storage_type:'常温',expire_date:dateAt(2)});await page.reload();await page.getByText(/可以消耗临期食用油/).waitFor();
  // A confirmed or expired meal shows status and a switch action, never a silent vote.
  const g=await api('/gatherings','POST',{name:'已定晚餐',type:'daily',date:`${dateAt(1)} 18:30`,dish_ids:[dish.id]});await api(`/gatherings/${g.id}/final-menu`,'POST',{dish_ids:[dish.id]});
  for(let n=2;n<15;n++)await api('/gatherings','POST',{name:`餐桌记忆${n}`,type:'daily',date:`${dateAt(n)} 18:30`,dish_ids:[dish.id]});
  await page.reload();await nav('点餐历史');await page.locator('.history-page input').fill('餐桌记忆');await page.getByText('☾ 晚餐',{exact:true}).click();
  await page.locator('.history-card').last().scrollIntoViewIfNeeded();await page.waitForTimeout(200);const before=await page.evaluate(()=>scrollY);assert(before>100);
  await page.locator('.history-card').last().click();await page.getByText('继续挑选想吃的菜',{exact:true}).waitFor();await page.locator('.back').click();
  await page.waitForFunction(y=>Math.abs(scrollY-y)<10,before);assert.equal(await page.locator('.history-page input').inputValue(),'餐桌记忆');assert.match(await page.locator('.history-filters .active').first().innerText(),/晚餐/);
  await page.locator('.history-page input').fill('');await page.locator('.history-card').filter({hasText:'已定晚餐'}).waitFor();await page.locator('.history-card').last().scrollIntoViewIfNeeded();await page.waitForTimeout(200);const resultScroll=await page.evaluate(()=>scrollY);
  await page.locator('.history-card').last().click();await page.locator('.result-title').waitFor();await page.getByText('返回点餐历史',{exact:true}).click();await page.waitForFunction(y=>Math.abs(scrollY-y)<10,resultScroll);
  await page.locator('.history-page input').fill('已定晚餐');await page.locator('.history-card').click();await page.locator('.result-title').waitFor();await nav('菜谱');await page.locator('.context-pill').filter({hasText:'待做饭'}).waitFor();await page.getByText('切换餐次',{exact:true}).waitFor();
  const votes=(await api(`/gatherings/${g.id}`)).votes;await page.locator('.vote-btn').first().click();await page.getByText('为哪一餐点菜',{exact:true}).waitFor();await page.locator('.modal-panel .close').click();assert.deepEqual((await api(`/gatherings/${g.id}`)).votes,votes);
  await nav('我的');await page.getByText('关于一起吃饭',{exact:true}).click();const version=await api('/version');await page.getByText(new RegExp(version.commit)).waitFor();assert.match(await page.locator('.modal-panel').innerText(),/前端 v3\.0\.0[\s\S]*后端 v3\.0\.0/);
  const bundle=await context.request.get(base+'/build-info.json');assert.deepEqual(await bundle.json(),version);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);assert.deepEqual(errors,[]);await page.screenshot({path:'/private/tmp/family-inventory-about.png',fullPage:true});
  console.log('PASS: 12/10/3/2 and 13/10/3/2 batch counts, filters/banner, recommendation consumption, confirmed meal switch, history scroll, SMS visibility switch, frontend/backend build metadata.');
 } catch(e){if(page){await page.screenshot({path:'/private/tmp/family-inventory-failure.png',fullPage:true});console.error((await page.locator('body').innerText()).slice(-2300));}throw e;}
 finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
