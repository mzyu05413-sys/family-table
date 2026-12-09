from datetime import datetime, timedelta
from io import BytesIO
from PIL import Image
from tests.test_workflow import c, login
from backend.main import get, save, db

def setup_meal():
    h,_=login('家长')
    c.post('/api/families',headers=h,json={'name':'闭环家庭'})
    d=c.post('/api/dishes',headers=h,json={'name':'花生米','servings':2,'allergens':['花生'],'ingredients':[{'name':'花生','quantity':0.1,'unit':'kg'}]}).json()
    now=datetime.now()
    p={'name':'明天晚餐','type':'daily','date':(now+timedelta(days=2)).strftime('%Y-%m-%d %H:%M'),'order_deadline':(now+timedelta(days=1)).strftime('%Y-%m-%d %H:%M'),'dish_ids':[d['id']],'servings':4}
    g=c.post('/api/gatherings',headers=h,json=p).json()
    return h,d,g,p

def test_chef_can_confirm_and_duplicate_is_explicit():
    h,d,_,payload=setup_meal()
    f=c.get('/api/families/current',headers=h).json()
    chef,mid=login('主厨')
    c.post('/api/families/join',headers=chef,json={'token':f['invite']})
    payload.update(chef_id=mid)
    assert c.post('/api/gatherings',headers=h,json=payload).status_code==409
    payload['allow_duplicate']=True
    g=c.post('/api/gatherings',headers=h,json=payload).json()
    assert mid in g['members']
    assert c.post(f"/api/gatherings/{g['id']}/final-menu",headers=chef,json={'dish_ids':[d['id']]}).status_code==200
    payload['chef_id']='not-a-member'
    assert c.post('/api/gatherings',headers=h,json=payload).status_code==400

def test_complete_without_stock():
    h,d,g,_=setup_meal()
    path=f"/api/gatherings/{g['id']}/complete"
    assert c.post(path,headers=h).status_code==409
    c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']]})
    other,_=login('外人');c.post('/api/families',headers=other,json={'name':'另一家'})
    assert c.post(path,headers=other).status_code in (403,404)
    before=c.get('/api/fridge',headers=h).json()
    first=c.post(path,headers=h)
    assert first.status_code==200 and first.json()['status']=='completed'
    assert c.post(path,headers=h).json()==first.json()
    assert c.get('/api/fridge',headers=h).json()==before

def test_family_member_can_create_meal():
    h,d,_,payload=setup_meal()
    f=c.get('/api/families/current',headers=h).json()
    member,mid=login('做饭家人')
    assert c.post('/api/families/join',headers=member,json={'token':f['invite']}).status_code==200
    result=c.post('/api/gatherings',headers=member,json=payload)
    assert result.status_code==409
    payload['allow_duplicate']=True
    payload['chef_id']=mid
    result=c.post('/api/gatherings',headers=member,json=payload)
    assert result.status_code==200
    g=result.json()
    assert g['creator_id']==mid and g['family_id']==f['id']
    assert c.post(f"/api/gatherings/{g['id']}/final-menu",headers=member,json={'dish_ids':[d['id']]}).status_code==200
    outsider,_=login('其他家庭成员')
    assert c.post('/api/gatherings',headers=outsider,json=payload).status_code==400
    c.post('/api/families',headers=outsider,json={'name':'别家'})
    assert c.post('/api/gatherings',headers=outsider,json=payload).status_code==403

def test_stock_cook_idempotency_and_servings():
    h,d,g,_=setup_meal()
    assert d['ingredients'][0]['unit']=='g'
    r=c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']]}).json()
    i=r['items'][0];assert i['quantity']==200
    assert c.post(f"/api/gatherings/{g['id']}/cook",headers=h).status_code==409
    c.put(f"/api/gatherings/{g['id']}/shopping-list/{i['id']}",headers=h,json={'complete':True})
    for _ in range(2):assert c.post(f"/api/gatherings/{g['id']}/stock",headers=h).status_code==200
    assert sum(x['quantity'] for x in c.get('/api/fridge',headers=h).json())==200
    for _ in range(2):assert c.post(f"/api/gatherings/{g['id']}/cook",headers=h).status_code==200
    assert sum(x['quantity'] for x in c.get('/api/fridge',headers=h).json())==0
    assert c.get('/api/recommendations',headers=h).json()[0]['cooked_count']==1

def test_deadline_allergy_and_closed_invite():
    h,d,g,p=setup_meal()
    c.put('/api/users/me',headers=h,json={'nickname':'爸爸','allergies':['花生']})
    assert c.get('/api/recommendations',headers=h).json()==[]
    assert c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']]}).status_code==409
    stored=get('gatherings',g['id']);stored['order_deadline']='2000-01-01 12:00';save('gatherings',stored)
    assert c.post(f"/api/gatherings/{g['id']}/votes/{d['id']}",headers=h).status_code==409
    assert c.delete(f"/api/gatherings/{g['id']}/votes/{d['id']}",headers=h).status_code==409
    assert c.put(f"/api/gatherings/{g['id']}",headers=h,json=p).status_code==409
    assert c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']],'allergy_confirmed':True}).status_code==200
    assert c.post(f"/api/gatherings/{g['id']}/cancel",headers=h).status_code==200
    assert c.post('/api/gatherings/join',headers=h,json={'token':g['invite']}).status_code in (404,409)
    p['order_deadline']=p['date']
    assert c.post('/api/gatherings',headers=h,json=p).status_code==422

def test_avatar_and_week_isolation():
    h,d,g,p=setup_meal();other,_=login('其他家庭');c.post('/api/families',headers=other,json={'name':'其他'})
    buf=BytesIO();Image.new('RGB',(800,400),'red').save(buf,format='PNG')
    r=c.post('/api/uploads/avatar',headers=h,files={'image':('avatar.png',buf.getvalue(),'image/png')})
    assert r.status_code==200
    im=Image.open(BytesIO(c.get(r.json()['url']).content));assert im.size==(512,512)
    assert c.post('/api/uploads/avatar',headers=h,files={'image':('bad.png',b'bad','image/png')}).status_code==415
    plan={'start':'2030-01-07','days':{'2030-01-07':[d['id']]}}
    assert c.put('/api/week-plan',headers=h,json=plan).status_code==200
    assert c.put('/api/week-plan',headers=other,json=plan).status_code==400
    assert c.get('/api/week-plan?start=2030-01-07',headers=other).json()['days']=={}

def test_phone_unique_identity_otp_replay_and_rate_limit(monkeypatch):
    import httpx
    monkeypatch.setenv('SMS_GATEWAY_URL','https://sms.test/send')
    monkeypatch.setenv('SMS_GATEWAY_TOKEN','local-test-secret')
    sent=[]
    class Response:
        def raise_for_status(self):pass
    def send(url,**kwargs):sent.append(kwargs['json']);return Response()
    monkeypatch.setattr(httpx,'post',send)
    phone='13900000001'
    assert c.post('/api/auth/code',json={'phone':phone}).status_code==200
    assert c.post('/api/auth/code',json={'phone':phone}).status_code==429
    code=sent[-1]['code']
    wrong='000000' if code!='000000' else '111111'
    assert c.post('/api/auth/phone',json={'phone':phone,'code':wrong}).status_code==400
    first=c.post('/api/auth/phone',json={'phone':phone,'code':code}).json()
    assert c.post('/api/auth/phone',json={'phone':phone,'code':code}).status_code==400
    h={'Authorization':'Bearer '+first['token']}
    family=c.post('/api/families',headers=h,json={'name':'手机号家庭'}).json()
    assert c.post('/api/auth/code',json={'phone':phone}).status_code==200
    second=c.post('/api/auth/phone',json={'phone':phone,'code':sent[-1]['code']}).json()
    assert first['user']['id']==second['user']['id']
    assert second['user']['family_id']==family['id']

def test_demo_identity_and_old_session_binding():
    h,identity=login('旧体验账号')
    key=c.get('/api/auth/device-key').json()['key']
    assert c.post('/api/auth/demo-device',headers=h,json={'device_key':key}).status_code==200
    for _ in range(2):
        r=c.post('/api/auth/login',json={'demo':True,'device_key':key}).json()
        assert r['user']['id']==identity

def test_final_snapshot_protects_stock_and_history():
    h,d,g,_=setup_meal()
    final=c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']]}).json()
    c.put('/api/dishes/'+d['id'],headers=h,json={'name':'改名菜','ingredients':[{'name':'花生','quantity':999,'unit':'g'}]})
    i=final['items'][0]
    c.put(f"/api/gatherings/{g['id']}/shopping-list/{i['id']}",headers=h,json={'complete':True})
    c.post(f"/api/gatherings/{g['id']}/stock",headers=h)
    assert c.post(f"/api/gatherings/{g['id']}/cook",headers=h).status_code==200
    detail=c.get('/api/gatherings/'+g['id'],headers=h).json()
    assert detail['dishes'][0]['name']=='花生米'
    assert c.get('/api/fridge',headers=h).json()[0]['quantity']==0

def test_minimum_unit_conversion():
    h,_,_,_=setup_meal()
    r=c.post('/api/fridge',headers=h,json={'name':'面粉','quantity':1,'unit':'kg','minimum':2}).json()
    assert r['quantity']==1000 and r['minimum']==2000 and r['unit']=='g'

def test_replenish_and_import():
    h,_,_,_=setup_meal()
    f=c.post('/api/fridge',headers=h,json={'name':'鸡蛋','quantity':2,'unit':'个','minimum':6}).json()
    first=c.post(f"/api/fridge/{f['id']}/replenish",headers=h).json()
    second=c.post(f"/api/fridge/{f['id']}/replenish",headers=h).json()
    assert first['id']==second['id'] and first['quantity']==4
    c.put('/api/supplies/'+first['id'],headers=h,json={'complete':True})
    for _ in range(2):assert c.post('/api/supplies/stock',headers=h).status_code==200
    assert sum(x['quantity'] for x in c.get('/api/fridge',headers=h).json() if x['name']=='鸡蛋')==6
    assert c.put('/api/supplies/'+first['id'],headers=h,json={'complete':False}).status_code==409
    payload={'recipes':[{'name':'鸡蛋羹','ingredients':[{'name':'鸡蛋','quantity':2,'unit':'个'}]}]}
    assert c.post('/api/cookbook/import',headers=h,json=payload).json()['added']==1
    assert c.post('/api/cookbook/import',headers=h,json=payload).json()['skipped']==1

def test_member_edit_delete_active_dish_and_outsider_isolation():
    h,d,g,p=setup_meal()
    f=c.get('/api/families/current',headers=h).json()
    member,_=login('普通家人'); outsider,_=login('其他家庭')
    c.post('/api/families/join',headers=member,json={'token':f['invite']})
    c.post('/api/families',headers=outsider,json={'name':'外部家庭'})
    edit={'name':'家人修改的菜','ingredients':[{'name':'花生','quantity':100,'unit':'g'}]}
    assert c.put('/api/dishes/'+d['id'],headers=outsider,json=edit).status_code==403
    assert c.delete('/api/dishes/'+d['id'],headers=outsider).status_code==403
    assert c.put('/api/dishes/'+d['id'],headers=member,json=edit).status_code==200
    assert c.post('/api/uploads/dish-image',headers=member,files={'image':('dish.jpg',b'\xff\xd8\xfftest','image/jpeg')}).status_code==200
    c.post(f"/api/gatherings/{g['id']}/votes/{d['id']}",headers=h)
    assert c.delete('/api/dishes/'+d['id'],headers=member).status_code==200
    detail=c.get('/api/gatherings/'+g['id'],headers=h).json()
    assert detail['dish_ids']==[] and detail['votes']==[]
    assert c.get('/api/dishes',headers=h).json()==[]
    assert c.get('/api/recommendations',headers=h).json()==[]
    assert c.post('/api/gatherings',headers=h,json=p).status_code==409

def test_delete_confirmed_dish_preserves_menu_and_reset_avatar():
    h,d,g,_=setup_meal()
    c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']]})
    assert c.delete('/api/dishes/'+d['id'],headers=h).status_code==200
    assert c.get('/api/gatherings/'+g['id'],headers=h).json()['dishes'][0]['name']==d['name']
    before=c.get('/api/users/me',headers=h).json()
    assert c.delete('/api/users/me/avatar',headers=h).status_code==200
    after=c.get('/api/users/me',headers=h).json()
    assert after['avatar_url']=='' and after['nickname']==before['nickname'] and after['family_id']==before['family_id']
    assert c.get('/api/health').headers['cache-control']=='no-store'

def test_meal_type_and_result_attribution():
    h,d,_,payload=setup_meal()
    payload['meal_type']='lunch'
    g=c.post('/api/gatherings',headers=h,json=payload).json()
    c.post(f"/api/gatherings/{g['id']}/votes/{d['id']}",headers=h)
    assert c.post(f"/api/gatherings/{g['id']}/final-menu",headers=h,json={'dish_ids':[d['id']]}).status_code==200
    detail=c.get('/api/gatherings/'+g['id'],headers=h).json()
    assert detail['meal_type']=='lunch' and detail['status']=='confirmed'
    assert detail['votes'][0]['uid']==detail['creator_id']
    assert any(p['id']==detail['votes'][0]['uid'] for p in detail['people'])
    assert detail['final_ids']==[d['id']]
