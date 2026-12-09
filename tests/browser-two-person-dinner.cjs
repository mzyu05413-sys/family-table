/* Two independent UI sessions. API is limited to fixture setup, persistence assertions and retry simulation. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.env.FAMILY_TEST_URL || 'http://127.0.0.1:8092';
const dateAt=(offset)=>{const d=new Date();d.setDate(d.getDate()+offset);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
const idle=p=>p.locator('.loading-line').waitFor({state:'hidden'});
const nav=(p,label)=>p.locator('.nav-item').filter({hasText:label}).click();
async function eventually(check,message,timeout=16000){const start=Date.now();while(!(await check())){if(Date.now()-start>timeout)throw new Error(message);await new Promise(r=>setTimeout(r,150));}}
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});const contexts=[];const errors=[];
 try {
  async function person(name){
   const context=await browser.newContext({viewport:{width:390,height:844}});contexts.push(context);
   const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));await page.goto(base);
   await page.getByText('同一浏览器可返回原体验账号；清除浏览器数据后需要重新加入家庭',{exact:true}).waitFor();
   assert.equal(await page.getByText('手机号',{exact:true}).count(),0);
   const response=page.waitForResponse(r=>r.url().endsWith('/auth/login')&&r.request().method()==='POST');
   await page.getByText('开启本地体验 →',{exact:true}).click();const user=await(await response).json();
   const api=async(path,method='GET',data)=>{const r=await context.request.fetch(base+'/api'+path,{method,data,headers:{Authorization:`Bearer ${user.token}`}});assert.equal(r.ok(),true,`${path}: ${await r.text()}`);return r.json();};
   await api('/users/me','PUT',{nickname:name});
   return {page,api,id:user.user.id};
  }
  async function fixture(){
   const a=await person('甲主厨'),b=await person('乙家人');
   const family=await a.api('/families','POST',{name:'两个人的餐桌',demo:false});await b.api('/families/join','POST',{token:family.invite});
   const dish=await a.api('/dishes','POST',{name:'番茄炒蛋',servings:2,ingredients:[{name:'西红柿',quantity:2,unit:'个'},{name:'鸡蛋',quantity:3,unit:'个'},{name:'食用油',quantity:15,unit:'ml'},{name:'盐',quantity:2,unit:'g'}]});
   for(const [name,quantity,unit,category,storage_type] of [['番茄',1,'个','蔬菜','冷藏'],['鸡蛋',4,'个','蛋奶','冷藏'],['食用油',15,'ml','调料','常温'],['盐',2,'g','调料','常温']]) await a.api('/fridge','POST',{name,quantity,unit,category,storage_type,expire_date:name==='番茄'?dateAt(2):null});
   await a.page.reload();await b.page.reload();await a.page.locator('.daily-meals').waitFor();await b.page.locator('.daily-meals').waitFor();return {a,b,dish};
  }
  async function openHistoryResult(p){await nav(p,'点餐历史');await p.locator('.history-card').filter({hasText:'今天家庭点菜'}).click();await p.locator('.result-title').waitFor();}
  async function shopping(p){await p.getByText(/采购与库存（可选）/).click();await p.getByText('查看缺少的食材',{exact:true}).click();await p.locator('.shopping-tabs').waitFor();await idle(p);}
  for(const mode of ['complete','cook','skip']) {
   const {a,b,dish}=await fixture();
   await nav(b.page,'点餐历史');await b.page.getByText('安排第一餐',{exact:true}).waitFor();assert.equal(await b.page.getByText('清空筛选',{exact:true}).count(),0);
   await nav(b.page,'菜谱');await b.page.locator('.vote-btn').first().click();await b.page.getByText('为哪一餐点菜',{exact:true}).waitFor();
   await b.page.locator('.modal-panel .close').click();assert.equal((await b.api('/gatherings')).length,0);
   await b.page.locator('.vote-btn').first().click();await b.page.getByText('新建一餐',{exact:true}).click();
   await b.page.getByText('创建聚餐，一起点菜 →',{exact:true}).waitFor();await b.page.locator('.back').click();assert.equal((await b.api('/gatherings')).length,0);
   // A explicitly schedules tomorrow's dinner through the UI.
   await a.page.locator('.meal-day-picker').getByText(/^明天/).click();await a.page.getByText('安排晚餐',{exact:true}).click();
   await a.page.getByText('创建聚餐，一起点菜 →',{exact:true}).click();await a.page.getByText('我选好了',{exact:true}).waitFor();await idle(a.page);
   const meals=await a.api('/gatherings');const g=meals[0];assert.equal(g.meal_type,'dinner');assert.equal(g.date,`${dateAt(1)} 18:30`);assert.equal(g.servings,2);
   // A second future meal proves votes and cancellation do not leak into it (fixture only).
   const other=await a.api('/gatherings','POST',{name:'后天午餐',type:'daily',meal_type:'lunch',date:`${dateAt(2)} 12:00`,dish_ids:[dish.id],member_ids:[a.id,b.id]});
   // B picks the intended date/meal from the recipe card. No API vote calls.
   await nav(b.page,'菜谱');await b.page.locator('.vote-btn').first().click();
   await b.page.locator('.meal-choice').filter({hasText:g.date}).click();await idle(b.page);
   await b.page.locator('.vote-btn').filter({hasText:'撤回本餐'}).waitFor();
   assert.match(await b.page.locator('.context-pill').innerText(),/晚餐/);
   // Toggle off and back on: one member, one vote.
   await b.page.locator('.vote-btn').first().click();await idle(b.page);assert.equal((await b.api(`/gatherings/${g.id}`)).votes.length,0);
   await b.page.locator('.vote-btn').first().click();await idle(b.page);
   await nav(b.page,'首页');await b.page.locator('.meal-day-picker').getByText(/^明天/).click();await b.page.locator('.meal-arrangement').filter({hasText:g.name}).click();
   await b.page.getByText('我选好了',{exact:true}).click();await idle(b.page);
   await a.page.locator('.response-members').getByText('乙家人 · 已提交',{exact:true}).waitFor({timeout:16000});
   assert.equal((await a.api(`/gatherings/${g.id}`)).votes.length,1);assert.equal((await a.api(`/gatherings/${other.id}`)).votes.length,0);
   await a.page.getByText('主厨确认全家菜单',{exact:true}).click();await a.page.getByText('继续确认',{exact:true}).click();await a.page.getByText(/确定 1 道菜 · 查看点餐结果/).click();await a.page.locator('.result-title').waitFor();await idle(a.page);
   await b.page.getByText('待做饭',{exact:true}).waitFor({timeout:16000});await openHistoryResult(b.page);await b.page.getByText('乙家人 点的',{exact:true}).waitFor();
   const path=`/gatherings/${g.id}`;let list=await a.api(path+'/shopping-list');const tomato=list.items.find(i=>i.name==='西红柿');assert.equal(tomato.quantity,1);assert.equal(list.items.filter(i=>i.quantity>0).length,1);
   let before=await a.api('/fridge');
   if(mode!=='skip') {
    await shopping(b.page);const row=b.page.locator('.shopping-row').filter({hasText:'西红柿'});await row.click();await idle(b.page);await row.getByText('已购买',{exact:true}).waitFor();
    // A retries unchanged final confirmation using the page after B purchases.
    await a.page.getByText('调整这餐菜单',{exact:true}).click();await a.page.getByText(/确定 1 道菜 · 查看点餐结果/).click();await a.page.locator('.result-title').waitFor();
    await shopping(a.page);await a.page.locator('.shopping-row.completed').filter({hasText:'西红柿'}).waitFor({timeout:16000});
    list=await a.api(path+'/shopping-list');assert.equal(list.items.find(i=>i.name==='西红柿').id,tomato.id);assert.equal(list.items.find(i=>i.name==='西红柿').complete,true);
    if(mode==='complete') {
     await openHistoryResult(a.page);await a.page.getByText('调整这餐菜单',{exact:true}).click();
     await a.page.locator('.final-servings input').fill('4');await a.page.getByText(/确定 1 道菜 · 查看点餐结果/).click();
     await a.page.getByText('核对菜单变化',{exact:true}).waitFor();await a.page.getByText(/原已购 1个，新需采购 3个/).waitFor();
     await a.page.getByText('取消',{exact:true}).click();assert.deepEqual(await a.api(path+'/shopping-list'),list);
     await idle(a.page);await a.page.getByText(/确定 1 道菜 · 查看点餐结果/).click();await a.page.getByText('确认保存',{exact:true}).click();await a.page.locator('.result-title').waitFor();
     await b.page.getByText(/原已购 1个，新需采购 3个/).waitFor({timeout:16000});
     await a.page.getByText('调整这餐菜单',{exact:true}).click();await a.page.locator('.final-servings input').fill('2');await a.page.getByText(/确定 1 道菜 · 查看点餐结果/).click();await a.page.getByText('确认保存',{exact:true}).click();await a.page.locator('.result-title').waitFor();
     await b.page.getByText(/原已购 1个，新需采购 1个/).waitFor({timeout:16000});await b.page.locator('.shopping-row').filter({hasText:'西红柿'}).click();await idle(b.page);
     await shopping(a.page);
    }
    await b.page.getByText('已购食材加入冰箱',{exact:true}).click();await idle(b.page);await b.api(path+'/stock','POST',{}); // network retry only
    for(const person of [a,b]){const stock=await person.api('/fridge');assert.equal(stock.filter(i=>['番茄','西红柿'].includes(i.name)).reduce((n,i)=>n+i.quantity,0),2);assert.equal(stock.find(i=>i.name==='鸡蛋').quantity,4);}
    await eventually(async()=> (await a.page.locator('.shopping-row.completed').filter({hasText:'西红柿'}).filter({hasText:'已入库'}).count())===1,'chef list did not converge');
    before=await a.api('/fridge');await openHistoryResult(a.page);
   }
   if(mode==='cook'){await a.page.getByText(/采购与库存（可选）/).click();await a.page.getByText('今天做了 · 更新库存',{exact:true}).click();}
   else await a.page.getByText('这餐做好了 · 标记完成',{exact:true}).click();
   await a.page.getByText('这一餐，记下来啦',{exact:true}).waitFor();await idle(a.page);
   const endpoint=mode==='cook'?'/cook':'/complete';await a.api(path+endpoint,'POST',{});await a.api(path+endpoint,'POST',{});
   const after=await a.api('/fridge');if(mode==='cook') {for(const [name,q] of [['西红柿',0],['鸡蛋',1],['食用油',0],['盐',0]])assert.equal(after.filter(i=>(i.name==='番茄'?'西红柿':i.name)===name).reduce((n,i)=>n+i.quantity,0),q);} else assert.deepEqual(after,before);
   assert.equal((await a.api('/gatherings')).filter(g=>g.status==='completed').length,1);
   await nav(a.page,'点餐历史');await a.page.locator('.history-page input').fill('没有匹配的那一餐');await a.page.getByText('清空筛选',{exact:true}).waitFor();assert.equal(await a.page.getByText('安排第一餐',{exact:true}).count(),0);await a.page.getByText('清空筛选',{exact:true}).click();await a.page.locator('.history-card').first().waitFor();await eventually(async()=> (await a.page.locator('.history-page input').inputValue())==='', 'clear filters left search text behind',3000);
   assert.equal(await a.page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
   await a.page.screenshot({path:`/private/tmp/family-dinner-${mode}.png`,fullPage:true});console.log(`PASS two contexts: ${mode}; explicit meal, vote toggle/submit, chef confirmation, original purchase ID, stock retry, history idempotency.`);
   await a.page.context().close();await b.page.context().close();
  }
  assert.deepEqual(errors,[]);
 } catch(e) {for(let i=0;i<contexts.length;i++){for(const p of contexts[i].pages()){await p.screenshot({path:`/private/tmp/family-dinner-failure-${i}.png`,fullPage:true}).catch(()=>{});console.error(`PAGE ${i}:`,(await p.locator('body').innerText().catch(()=>'' )).slice(-2500));}}throw e;}
 finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
