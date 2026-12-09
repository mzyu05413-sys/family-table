"""Family meals: preferences, inventory transitions, weekly planning and phone identity."""
import hashlib
import hmac
import io
import os
import secrets
import time
from datetime import date, datetime, timedelta
from fastapi import Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from PIL import Image, ImageOps, UnidentifiedImageError


def conflicts(dishes, people):
    result=[]
    groups={'海鲜':['鱼','虾','蟹','贝','蛤','蚝'], '牛奶':['奶','乳'], '花生':['花生'], '鸡蛋':['鸡蛋','蛋液']}
    for d in dishes:
        text='、'.join(d.get('allergens',[])+[i['name'] for i in d['ingredients']])
        for p in people:
            for field,severity in [('allergies','allergy'),('dislikes','dislike')]:
                for item in p.get(field,[]):
                    if any(word in text for word in groups.get(item,[item])):
                        result.append(dict(did=d['id'],uid=p['id'],severity=severity,message=f"{p['nickname']}：{'过敏' if severity=='allergy' else '不吃'} {item}"))
            if d.get('spicy_level','不辣')!='不辣' and '不吃辣' in p.get('tastes',[]):
                result.append(dict(did=d['id'],uid=p['id'],severity='dislike',message=f"{p['nickname']}：不吃辣"))
    return result

def normalize(i):
    factors={'kg':('g',1000),'斤':('g',500),'L':('ml',1000),'l':('ml',1000)}
    result=dict(i)
    if result['unit'] in factors:
        result['unit'],factor=factors[result['unit']]
        result['quantity']=round(result['quantity']*factor,4)
        if 'minimum' in result:result['minimum']=round(result['minimum']*factor,4)
    return result


class Phone(BaseModel):
    phone:str=Field(pattern=r'^1[3-9]\d{9}$')


class PhoneLogin(Phone):
    code:str=Field(pattern=r'^\d{6}$')
    nickname:str=Field(default='家人',min_length=1,max_length=30)


class WeekPlan(BaseModel):
    start:date
    days:dict[str,list[str]]

class SupplyState(BaseModel):
    complete:bool

class ImportRecipes(BaseModel):
    recipes:list[dict]=Field(min_length=1,max_length=100)


def register(app, context):
    db=context['db']; get=context['get']; save=context['save']; uid=context['uid']
    user=context['user']; family=context['family']; gathering=context['gathering']; fail=context['fail']; allof=context['allof']
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS phone_accounts(phone TEXT PRIMARY KEY,uid TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS otp(phone TEXT PRIMARY KEY,digest TEXT,expires REAL,sent REAL,attempts INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS meal_events(gid TEXT,event TEXT,PRIMARY KEY(gid,event));''')
    for item in allof('fridge'):
        save('fridge',normalize(item))
    for item in allof('dishes'):
        item['ingredients']=[normalize(i) for i in item['ingredients']];save('dishes',item)
    for p in allof('users'):
        note=p.get('dietary_note','')
        if 'allergies' not in p:
            p['allergies']=[x for x in ['花生','海鲜','牛奶','鸡蛋'] if x+'过敏' in note]
            p['dislikes']=[x for x in ['香菜','肥肉','动物内脏'] if '不吃'+x in note]
            p['tastes']=[x for x in ['不吃辣','少盐','少油'] if x in note]
            save('users',p)

    @app.get('/api/auth/options')
    def options():
        return {'phone_enabled':bool(os.environ.get('SMS_GATEWAY_URL') and os.environ.get('SMS_GATEWAY_TOKEN')), 'demo_enabled':os.environ.get('ENABLE_DEMO','1')=='1'}

    @app.post('/api/cookbook/import')
    def import_recipes(p:ImportRecipes,u=Depends(user)):
        f=context['owner'](u)
        try: parsed=[context['Dish'](**d).model_dump() for d in p.recipes]
        except ValueError:raise HTTPException(422,'菜谱格式有误，请检查名称、食材数量和单位')
        existing={d['name'] for d in allof('dishes') if d['family_id']==f['id'] and not d.get('archived')};added=0
        for d in parsed:
            if d['name'] in existing:continue
            save('dishes',{**d,'id':uid(),'family_id':f['id']});existing.add(d['name']);added+=1
        return {'added':added,'skipped':len(parsed)-added}

    @app.post('/api/auth/code')
    def send_code(p:Phone):
        url=os.environ.get('SMS_GATEWAY_URL',''); key=os.environ.get('SMS_GATEWAY_TOKEN','')
        fail(url.startswith('https://') and bool(key),'短信服务尚未开通，请联系家庭管理员',503)
        now=time.time(); code=f'{secrets.randbelow(1000000):06d}'
        digest=hmac.new(key.encode(),(p.phone+code).encode(),hashlib.sha256).hexdigest()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT sent FROM otp WHERE phone=?',(p.phone,)).fetchone()
            fail(not row or now-row['sent']>=60,'请稍后再获取验证码',429)
            c.execute('INSERT OR REPLACE INTO otp VALUES(?,?,?,?,0)',(p.phone,digest,now+300,now))
        import httpx
        try:
            r=httpx.post(url,headers={'Authorization':'Bearer '+key},json={'phone':p.phone,'code':code,'expires_in':300},timeout=10)
            r.raise_for_status()
        except Exception:
            with db() as c:c.execute('DELETE FROM otp WHERE phone=? AND digest=?',(p.phone,digest))
            raise HTTPException(502,'短信发送失败，请稍后重试')
        return {'ok':True,'retry_after':60}

    @app.post('/api/auth/phone')
    def phone_login(p:PhoneLogin):
        key=os.environ.get('SMS_GATEWAY_TOKEN','')
        fail(bool(key),'短信服务尚未开通',503)
        digest=hmac.new(key.encode(),(p.phone+p.code).encode(),hashlib.sha256).hexdigest()
        valid=False
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM otp WHERE phone=?',(p.phone,)).fetchone()
            if row and row['expires']>time.time() and row['attempts']<5:
                valid=hmac.compare_digest(row['digest'],digest)
                c.execute('UPDATE otp SET attempts=attempts+1 WHERE phone=?',(p.phone,))
                if valid:
                    c.execute('DELETE FROM otp WHERE phone=?',(p.phone,))
                    account=c.execute('SELECT uid FROM phone_accounts WHERE phone=?',(p.phone,)).fetchone()
                    identity=account['uid'] if account else uid()
                    if not account:
                        import json
                        new=dict(id=identity,openid='phone:'+identity,phone=p.phone,nickname=p.nickname,family_id=None,dietary_note='')
                        c.execute('INSERT INTO records VALUES(?,?,?)',('users',identity,json.dumps(new,ensure_ascii=False)))
                        c.execute('INSERT INTO phone_accounts VALUES(?,?)',(p.phone,identity))
                    token=secrets.token_urlsafe(32)
                    c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,identity,time.time()+604800))
        fail(valid,'验证码无效或已过期',400)
        return dict(token=token,user=context['public_user'](get('users',identity)))

    @app.post('/api/uploads/avatar')
    async def avatar(image:UploadFile=File(...),u=Depends(user)):
        data=await image.read(5*1024*1024+1)
        fail(len(data)<=5*1024*1024,'头像不能超过 5MB',413)
        try:
            with Image.open(io.BytesIO(data)) as im:
                fail(im.format in ('JPEG','PNG','WEBP'),'只支持 JPG、PNG 和 WebP',415)
                fail(im.width*im.height<=20000000,'图片尺寸过大',413)
                output=ImageOps.fit(ImageOps.exif_transpose(im).convert('RGB'),(512,512))
                name=secrets.token_hex(16)+'.jpg'
                output.save(context['UPLOAD_DIR']/name,quality=85)
        except (UnidentifiedImageError,OSError,Image.DecompressionBombError):
            raise HTTPException(415,'无法读取这张图片')
        u['avatar_url']='/uploads/'+name;save('users',u)
        return {'url':u['avatar_url']}

    @app.delete('/api/users/me/avatar')
    def reset_avatar(u=Depends(user)):
        u['avatar_url']='';save('users',u);return {'ok':True}

    @app.get('/api/gatherings/{gid}/conflicts')
    def meal_conflicts(gid:str,u=Depends(user)):
        g=gathering(gid,u)
        return conflicts([get('dishes',i) for i in g['dish_ids']],[get('users',i) for i in g['members']])

    @app.get('/api/recommendations')
    def recommendations(u=Depends(user)):
        f=family(u);ds=[d for d in allof('dishes') if d['family_id']==f['id'] and not d.get('archived')]
        people=[get('users',i) for i in f['members']]
        warnings=conflicts(ds,people)
        stock=[i for i in allof('fridge') if i['family_id']==f['id'] and (not i.get('expire_date') or i['expire_date']>=str(date.today()))]
        meals=[g for g in allof('gatherings') if g['family_id']==f['id'] and g['status']=='completed']
        with db() as c:favorites=[dict(r) for r in c.execute('SELECT did,uid FROM favorites') if r['uid'] in f['members']]
        result=[]
        for d in ds:
            history=[g for g in meals if d['id'] in g['final_ids']]
            recent=[g for g in history if (date.today()-date.fromisoformat(g.get('completed_at',g['date'])[:10])).days<7]
            if any(w['did']==d['id'] and w['severity']=='allergy' for w in warnings) or len(recent)>=2:continue
            matched=sum(sum(i['quantity'] for i in stock if i['name']==ing['name'] and i['unit']==ing['unit'])>=ing['quantity'] for ing in d['ingredients'])
            ratio=round(100*matched/max(1,len(d['ingredients'])));score=ratio
            reasons=[f'冰箱已有 {ratio}% 食材']
            expiring=next((i['name'] for i in stock if i.get('expire_date') and (date.fromisoformat(i['expire_date'])-date.today()).days<=3 and any(x['name']==i['name'] for x in d['ingredients'])),None)
            if expiring:score+=35;reasons.insert(0,'可以消耗临期'+expiring)
            favorite=next((x for x in favorites if x['did']==d['id']),None)
            if favorite:score+=15;reasons.append(get('users',favorite['uid'])['nickname']+'收藏')
            last=max((g.get('completed_at',g['date']) for g in history),default='')
            if last:
                since=(date.today()-date.fromisoformat(last[:10])).days
                if since<3:score-=70
                elif since>=7:score+=10;reasons.append(f'{since}天没吃过')
            if any(w['did']==d['id'] for w in warnings):score-=50
            result.append(dict(did=d['id'],score=score,reasons=reasons,cooked_count=len(history),last_cooked=last))
        return sorted(result,key=lambda x:x['score'],reverse=True)

    @app.post('/api/gatherings/{gid}/cancel')
    def cancel(gid:str,u=Depends(user)):
        g=gathering(gid,u,True)
        fail(g['status']!='completed','已完成的菜单不能取消',409)
        g['status']='cancelled';g['invite']='';return save('gatherings',g)

    @app.post('/api/gatherings/{gid}/stock')
    def stock(gid:str,u=Depends(user)):
        g=gathering(gid,u);fail(g['family_id']==family(u)['id'])
        import json
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            g=json.loads(c.execute("SELECT body FROM records WHERE kind='gatherings' AND id=?",(gid,)).fetchone()['body'])
            fail(g['status']=='confirmed','请先确定菜单',409)
            row=c.execute("SELECT body FROM records WHERE kind='shopping' AND id=?",(gid,)).fetchone()
            fail(row is not None,'采购清单不存在',404); shopping=json.loads(row['body'])
            for item in shopping['items']:
                if item['quantity']>0 and item['complete'] and not item.get('stocked'):
                    entry=dict(id=uid(),family_id=g['family_id'],name=item['name'],quantity=item['quantity'],unit=item['unit'],emoji=item.get('emoji','🥬'),category='蔬菜',storage_type='冷藏',purchase_date=str(date.today()),expire_date=None,note='采购入库，请补充保质期')
                    c.execute('INSERT INTO records VALUES(?,?,?)',('fridge',entry['id'],json.dumps(entry,ensure_ascii=False)))
                    item['stocked']=True
            c.execute("UPDATE records SET body=? WHERE kind='shopping' AND id=?",(json.dumps(shopping,ensure_ascii=False),gid))
        return shopping

    @app.post('/api/gatherings/{gid}/complete')
    def complete_meal(gid:str,u=Depends(user)):
        g=gathering(gid,u)
        fail(g['family_id']==family(u)['id'])
        import json
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            g=json.loads(c.execute("SELECT body FROM records WHERE kind='gatherings' AND id=?",(gid,)).fetchone()['body'])
            if g['status']=='completed':return g
            fail(g['status']=='confirmed','请先确定菜单',409)
            g.update(status='completed',completed_at=datetime.now().isoformat(' ',timespec='minutes'),completed_by=u['id'],invite='')
            c.execute("UPDATE records SET body=? WHERE kind='gatherings' AND id=?",(json.dumps(g,ensure_ascii=False),gid))
        return g

    @app.post('/api/gatherings/{gid}/cook')
    def cook(gid:str,u=Depends(user)):
        g=gathering(gid,u,True)
        import json
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            g=json.loads(c.execute("SELECT body FROM records WHERE kind='gatherings' AND id=?",(gid,)).fetchone()['body'])
            if g['status']=='completed':return g
            fail(g['status']=='confirmed','请先确定菜单',409)
            stock=[json.loads(r['body']) for r in c.execute("SELECT body FROM records WHERE kind='fridge'")]
            stock=[i for i in stock if i['family_id']==g['family_id'] and (not i.get('expire_date') or i['expire_date']>=str(date.today()))]
            stock.sort(key=lambda x:x.get('expire_date') or '9999')
            shopping=json.loads(c.execute("SELECT body FROM records WHERE kind='shopping' AND id=?",(gid,)).fetchone()['body'])
            needs={(i['name'],i['unit']):i['required'] for i in shopping['items']}
            for (name,unit),amount in needs.items():
                entries=[i for i in stock if i['name']==name and i['unit']==unit]
                fail(sum(i['quantity'] for i in entries)+0.0001>=amount,f'{name}库存不足，请先将采购食材入库',409)
                for i in entries:
                    used=min(amount,i['quantity']);i['quantity']=round(i['quantity']-used,4);amount-=used
            for i in stock:c.execute("UPDATE records SET body=? WHERE kind='fridge' AND id=?",(json.dumps(i,ensure_ascii=False),i['id']))
            g.update(status='completed',completed_at=datetime.now().isoformat(' ',timespec='minutes'),invite='')
            c.execute("UPDATE records SET body=? WHERE kind='gatherings' AND id=?",(json.dumps(g,ensure_ascii=False),gid))
        return g

    @app.get('/api/week-plan')
    def week(start:date,u=Depends(user)):
        fid=family(u)['id'];key=f'{fid}:{start}'
        return next((x for x in allof('weekplans') if x['id']==key),dict(id=key,start=str(start),days={}))

    @app.put('/api/week-plan')
    def save_week(p:WeekPlan,u=Depends(user)):
        fid=family(u)['id'];valid={x['id'] for x in allof('dishes') if x['family_id']==fid and not x.get('archived')}
        fail(len(p.days)<=7,'最多安排七天',400)
        for day,ids in p.days.items():
            try: within=0<=(date.fromisoformat(day)-p.start).days<7
            except ValueError: within=False
            fail(within and len(ids)<=30 and set(ids)<=valid,'日期或菜品无效',400)
        return save('weekplans',dict(id=f'{fid}:{p.start}',family_id=fid,start=str(p.start),days=p.days))

    @app.get('/api/supplies')
    def supplies(u=Depends(user)):
        fid=family(u)['id']
        return [x for x in allof('supplies') if x['family_id']==fid and not x.get('stocked')]

    @app.post('/api/fridge/{iid}/replenish')
    def replenish(iid:str,u=Depends(user)):
        fid=family(u)['id'];item=get('fridge',iid);fail(item['family_id']==fid)
        import json
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            key=hashlib.sha256((fid+'|'+item['name']+'|'+item['unit']).encode()).hexdigest()
            r=c.execute("SELECT body FROM records WHERE kind='supplies' AND id=?",(key,)).fetchone()
            if r and not json.loads(r['body']).get('stocked'):return json.loads(r['body'])
            stock=[json.loads(r['body']) for r in c.execute("SELECT body FROM records WHERE kind='fridge'")]
            total=sum(x['quantity'] for x in stock if x['family_id']==fid and x['name']==item['name'] and x['unit']==item['unit'] and (not x.get('expire_date') or x['expire_date']>=str(date.today())))
            amount=max(0,item.get('minimum',0)-total)
            fail(amount>0,'库存足够，无需补货',409)
            entry=dict(id=key,family_id=fid,name=item['name'],unit=item['unit'],quantity=amount,emoji=item.get('emoji','🥬'),category=item.get('category','蔬菜'),storage_type=item.get('storage_type','冷藏'),complete=False,stocked=False)
            c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)',('supplies',key,json.dumps(entry,ensure_ascii=False)))
        return entry

    @app.put('/api/supplies/{sid}')
    def supply_state(sid:str,p:SupplyState,u=Depends(user)):
        entry=get('supplies',sid);fail(entry['family_id']==family(u)['id'])
        import json
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            entry=json.loads(c.execute("SELECT body FROM records WHERE kind='supplies' AND id=?",(sid,)).fetchone()['body'])
            fail(not entry.get('stocked'),'已入库',409)
            entry['complete']=p.complete
            c.execute("UPDATE records SET body=? WHERE kind='supplies' AND id=?",(json.dumps(entry,ensure_ascii=False),sid))
        return entry

    @app.post('/api/supplies/stock')
    def stock_supplies(u=Depends(user)):
        fid=family(u)['id']
        import json
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            entries=[json.loads(r['body']) for r in c.execute("SELECT body FROM records WHERE kind='supplies'")]
            for entry in entries:
                if entry['family_id']!=fid or not entry['complete'] or entry.get('stocked'):continue
                item={k:entry[k] for k in ('name','unit','quantity','emoji','category','storage_type')}
                item.update(id=uid(),family_id=fid,purchase_date=str(date.today()),expire_date=None,note='常备食材补货，请补充保质期',minimum=0)
                c.execute('INSERT INTO records VALUES(?,?,?)',('fridge',item['id'],json.dumps(item,ensure_ascii=False)))
                entry['stocked']=True
                c.execute("UPDATE records SET body=? WHERE kind='supplies' AND id=?",(json.dumps(entry,ensure_ascii=False),entry['id']))
        return {'ok':True}
