import os,tempfile
from datetime import datetime, timedelta
def future_date(): return (datetime.now()+timedelta(days=3)).strftime("%Y-%m-%d 18:30")
os.environ['DATABASE_PATH']=tempfile.mktemp(suffix='.sqlite')
from fastapi.testclient import TestClient
from backend.main import app
c=TestClient(app)
def login(name):
    r=c.post('/api/auth/login',json={'nickname':name,'demo':True});assert r.status_code==200
    return {'Authorization':'Bearer '+r.json()['token']},r.json()['user']['id']
def test_full_workflow_and_guest_permissions():
    h,host=login('主人');guest,guestid=login('朋友');other,_=login('其他人')
    f=c.post('/api/families',headers=h,json={'name':'测试之家','demo':True}).json()
    ds=c.get('/api/dishes',headers=h).json();tomato=next(d for d in ds if d['name']=='番茄炒蛋');noodles=next(d for d in ds if d['name']=='番茄鸡蛋面')
    g=c.post('/api/gatherings',headers=h,json={'name':'朋友来吃饭','type':'friend','date':future_date(),'dish_ids':[tomato['id'],noodles['id']]}).json();gid=g['id']
    assert c.get('/api/gatherings/'+gid,headers=other).status_code==403
    assert c.post('/api/gatherings/join',headers=guest,json={'token':g['invite']}).status_code==200
    assert c.get('/api/fridge',headers=guest).status_code==400
    assert 'invite' not in c.get('/api/gatherings/'+gid,headers=guest).json()
    assert 'invite' not in c.get('/api/gatherings',headers=guest).json()[0]
    for _ in range(2):assert c.post(f'/api/gatherings/{gid}/votes/{tomato["id"]}',headers=guest).status_code==200
    detail=c.get('/api/gatherings/'+gid,headers=h).json();assert len(detail['votes'])==1
    assert c.post(f'/api/gatherings/{gid}/final-menu',headers=guest,json={'dish_ids':[tomato['id']]}).status_code==403
    assert c.post(f'/api/gatherings/{gid}/messages',headers=guest,json={'content':'我不吃辣～'}).status_code==200
    r=c.post(f'/api/gatherings/{gid}/final-menu',headers=h,json={'dish_ids':[tomato['id'],noodles['id']]}).json()
    eggs=next(i for i in r['items'] if i['name']=='鸡蛋');assert eggs['required']==5 and eggs['quantity']==0
    tomatoes=next(i for i in r['items'] if i['name']=='西红柿');assert tomatoes['required']==4 and tomatoes['quantity']==0
    missing=next(i for i in r['items'] if i['name']=='面条');assert missing['quantity']==200
    assert c.put(f'/api/gatherings/{gid}/shopping-list/{missing["id"]}',headers=guest,json={'complete':True}).status_code==403
    assert c.put(f'/api/gatherings/{gid}/shopping-list/{missing["id"]}',headers=h,json={'complete':True,'expected_revision':r['revision']}).status_code==200
    assert next(i for i in c.get(f'/api/gatherings/{gid}/shopping-list',headers=h).json()['items'] if i['id']==missing['id'])['complete']
    assert c.post(f'/api/gatherings/{gid}/votes/{tomato["id"]}',headers=h).status_code==409

def test_stock_expiry_units_and_family_isolation():
    h,_=login('家庭A');b,_=login('家庭B');c.post('/api/families',headers=h,json={'name':'A'});c.post('/api/families',headers=b,json={'name':'B'})
    dish=c.post('/api/dishes',headers=h,json={'name':'鸡蛋羹','ingredients':[{'name':'鸡蛋','quantity':4,'unit':'个'}]}).json()
    expired=c.post('/api/fridge',headers=h,json={'name':'鸡蛋','quantity':10,'unit':'个','expire_date':'2000-01-01'}).json()
    c.post('/api/fridge',headers=h,json={'name':'鸡蛋','quantity':2,'unit':'个'})
    c.post('/api/fridge',headers=h,json={'name':'鸡蛋','quantity':100,'unit':'g'})
    assert c.delete('/api/fridge/'+expired['id'],headers=b).status_code==403
    assert c.get('/api/dishes',headers=b).json()==[]
    g=c.post('/api/gatherings',headers=h,json={'name':'晚饭','type':'family','date':future_date(),'dish_ids':[dish['id']]}).json()
    item=c.post('/api/gatherings/'+g['id']+'/final-menu',headers=h,json={'dish_ids':[dish['id']]}).json()['items'][0]
    assert item['available']==2 and item['quantity']==2
    assert c.post('/api/fridge',headers=h,json={'name':'盐','quantity':-1,'unit':'g'}).status_code==422
    assert c.get('/api/fridge').status_code==401

def test_family_join_transfer_and_profile():
    h,host=login('家长');m,member=login('家人');f=c.post('/api/families',headers=h,json={'name':'家庭'}).json()
    assert c.post('/api/families/join',headers=m,json={'token':f['invite']}).status_code==200
    assert c.post('/api/dishes',headers=m,json={'name':'汤','ingredients':[{'name':'盐','quantity':1,'unit':'g'}]}).status_code==403
    assert c.put('/api/users/me',headers=m,json={'nickname':'小雨','dietary_note':'花生过敏'}).status_code==200
    assert c.put('/api/families/admin/'+member,headers=h).status_code==200
    assert c.delete('/api/families/members/'+member,headers=h).status_code==403
    assert c.delete('/api/families/members/'+host,headers=m).status_code==200


def test_gathering_edit_and_invalid_votes():
    h,_=login('编辑主人');f=c.post('/api/families',headers=h,json={'name':'编辑家庭','demo':True}).json()
    ds=c.get('/api/dishes',headers=h).json()
    payload={'name':'原聚餐','type':'friend','date':future_date(),'dish_ids':[ds[0]['id'],ds[1]['id']]}
    g=c.post('/api/gatherings',headers=h,json=payload).json();gid=g['id']
    assert c.post(f"/api/gatherings/{gid}/votes/{ds[0]['id']}",headers=h).status_code==200
    payload.update(name='修改聚餐',dish_ids=[ds[1]['id']])
    assert c.put('/api/gatherings/'+gid,headers=h,json=payload).status_code==200
    detail=c.get('/api/gatherings/'+gid,headers=h).json()
    assert detail['name']=='修改聚餐' and detail['votes']==[]
    assert c.post(f"/api/gatherings/{gid}/votes/{ds[0]['id']}",headers=h).status_code==400
    assert c.post('/api/gatherings/'+gid+'/final-menu',headers=h,json={'dish_ids':[]}).status_code==422

def test_calendar_deadline_favorites_and_image_upload():
    h,_=login('收藏主人')
    c.post('/api/families',headers=h,json={'name':'收藏家庭','demo':True})
    dish=c.get('/api/dishes',headers=h).json()[0]
    payload={'name':'周末聚餐','type':'family','date':future_date(),'order_deadline':future_date().replace('18:30','16:30'),'dish_ids':[dish['id']]}
    gathering=c.post('/api/gatherings',headers=h,json=payload)
    assert gathering.status_code==200
    assert gathering.json()['order_deadline']==payload['order_deadline']
    payload['order_deadline']=future_date().replace('18:30','19:00')
    assert c.post('/api/gatherings',headers=h,json=payload).status_code==422
    assert c.post(f"/api/dishes/{dish['id']}/favorite",headers=h).status_code==200
    assert c.post(f"/api/gatherings/{gathering.json()['id']}/votes/{dish['id']}",headers=h).status_code==200
    preferences=c.get('/api/dishes/preferences',headers=h).json()
    assert dish['id'] in preferences['favorite_ids']
    assert preferences['frequencies'][dish['id']]==1
    upload=c.post('/api/uploads/dish-image',headers=h,files={'image':('dish.jpg',b'\xff\xd8\xfftest','image/jpeg')})
    assert upload.status_code==200
    assert c.get(upload.json()['url']).status_code==200
    assert c.post('/api/uploads/dish-image',headers=h,files={'image':('bad.txt',b'not an image','text/plain')}).status_code==415


def dinner_pair():
    """A fresh family and the two-person acceptance dinner; never use production data."""
    from datetime import date
    a, aid=login('甲主厨'); b,bid=login('乙家人')
    f=c.post('/api/families',headers=a,json={'name':'双人晚餐'}).json()
    assert c.post('/api/families/join',headers=b,json={'token':f['invite']}).status_code==200
    ingredients=[{'name':n,'quantity':q,'unit':u} for n,q,u in [('西红柿',2,'个'),('鸡蛋',3,'个'),('食用油',15,'ml'),('盐',2,'g')]]
    dish=c.post('/api/dishes',headers=a,json={'name':'番茄炒蛋','servings':2,'ingredients':ingredients}).json()
    for name,q,unit,category,storage in [('番茄',1,'个','蔬菜','冷藏'),('鸡蛋',4,'个','蛋奶','冷藏'),('食用油',15,'ml','调料','常温'),('盐',2,'g','调料','常温')]:
        r=c.post('/api/fridge',headers=a,json=dict(name=name,quantity=q,unit=unit,category=category,storage_type=storage,expire_date=str(date.today()+timedelta(days=2)) if name=='番茄' else None))
        assert r.status_code==200
    g=c.post('/api/gatherings',headers=a,json=dict(name='两人的晚餐',type='daily',date=future_date(),meal_type='dinner',servings=2,chef_id=aid,member_ids=[aid,bid],dish_ids=[dish['id']])).json()
    return a,b,dish,g


def final_list(a,d,g,**extra):
    r=c.post(f"/api/gatherings/{g['id']}/final-menu",headers=a,json={'dish_ids':[d['id']],**extra})
    assert r.status_code==200,r.text
    return r.json()


def buy_tomato(b,g,shopping):
    tomato=next(i for i in shopping['items'] if i['name']=='西红柿')
    assert tomato['quantity']==1
    r=c.put(f"/api/gatherings/{g['id']}/shopping-list/{tomato['id']}",headers=b,json={'complete':True,'expected_revision':shopping['revision']})
    assert r.status_code==200,r.text
    return r.json()


def test_dinner_retry_stock_and_two_completion_paths():
    from backend.ingredients import canonical
    for finish in ('complete','cook','skip-shopping'):
        a,b,d,g=dinner_pair();path=f"/api/gatherings/{g['id']}"
        for _ in range(2):assert c.post(path+'/votes/'+d['id'],headers=b).status_code==200
        assert c.put(path+'/response',headers=b,json={'status':'submitted'}).status_code==200
        detail=c.get(path,headers=a).json()
        assert len(detail['votes'])==1
        shopping=final_list(a,d,g)
        assert [i['name'] for i in shopping['items'] if i['quantity']>0]==['西红柿']
        original=c.get('/api/fridge',headers=a).json()
        if finish!='skip-shopping':
            bought=buy_tomato(b,g,shopping)
            # A retries the original request even after B's successful write.
            assert final_list(a,d,g,expected_revision=0)==bought
            for _ in range(2):assert c.post(path+'/stock',headers=b).status_code==200
            for user in (a,b):
                stock=c.get('/api/fridge',headers=user).json()
                assert sum(i['quantity'] for i in stock if canonical(i['name'])=='西红柿')==2
                assert sum(i['quantity'] for i in stock if i['name']=='鸡蛋')==4
            assert final_list(a,d,g)['items'][0]['stocked']
            original=c.get('/api/fridge',headers=a).json()
        end='/cook' if finish=='cook' else '/complete'
        one=c.post(path+end,headers=a);assert one.status_code==200,one.text
        assert c.post(path+end,headers=a).json()==one.json()
        after=c.get('/api/fridge',headers=a).json()
        if finish=='cook':
            for name,amount in [('西红柿',0),('鸡蛋',1),('食用油',0),('盐',0)]:
                assert sum(i['quantity'] for i in after if canonical(i['name'])==name)==amount
        else:assert after==original
        assert len([x for x in c.get('/api/gatherings',headers=a).json() if x['status']=='completed'])==1
        assert c.post(path+'/final-menu',headers=a,json={'dish_ids':[d['id']]}).status_code==409


def test_menu_edits_preview_and_purchased_difference():
    a,b,d,g=dinner_pair();path=f"/api/gatherings/{g['id']}"
    # An additional dish uses oil already required by the first dish.
    extra=c.post('/api/dishes',headers=a,json={'name':'凉拌番茄','ingredients':[{'name':'番茄','quantity':1,'unit':'个'},{'name':'食用油','quantity':5,'unit':'ml'}]}).json()
    from backend.main import get,save
    stored=get('gatherings',g['id']);stored['dish_ids'].append(extra['id']);save('gatherings',stored)
    bought=buy_tomato(b,g,final_list(a,d,g))
    payload={'dish_ids':[extra['id'],d['id']],'expected_revision':bought['revision']}
    preview=c.post(path+'/final-menu/preview',headers=a,json=payload)
    assert preview.status_code==200,preview.text
    pv=preview.json();assert pv['added_dishes']==['凉拌番茄']
    delta=next(x for x in pv['changes'] if x['name']=='西红柿')
    assert (delta['before'],delta['after'],delta['purchased'],delta['needed'])==(2,3,1,2)
    assert c.get(path+'/shopping-list',headers=b).json()==bought # preview does not mutate
    assert c.post(path+'/final-menu',headers=a,json=payload).status_code==409
    changed=c.post(path+'/final-menu',headers=a,json={**payload,'changes_confirmed':True}).json()
    old={i['name']:i for i in bought['items']};new={i['name']:i for i in changed['items']}
    assert old['鸡蛋']==new['鸡蛋']
    assert new['西红柿']['id']==old['西红柿']['id'] and new['西红柿']['complete'] and new['西红柿']['needs_review']
    assert new['西红柿']['purchased_quantity']==1
    # Same set, reversed order: no new IDs or recomputation.
    assert c.post(path+'/final-menu',headers=a,json={'dish_ids':[d['id'],extra['id']]}).json()==changed
    assert c.post(path+'/stock',headers=b).status_code==409
    checked=c.put(path+'/shopping-list/'+new['西红柿']['id'],headers=b,json={'complete':True,'expected_revision':changed['revision']}).json()
    assert next(i for i in checked['items'] if i['name']=='西红柿')['purchased_quantity']==2
    assert c.post(path+'/stock',headers=b).status_code==200
    assert c.post(path+'/final-menu',headers=a,json={'dish_ids':[d['id']],'expected_revision':checked['revision']+1,'changes_confirmed':True}).status_code==409


def test_final_transaction_rolls_back_on_interrupted_write(monkeypatch):
    from backend import menus
    from backend.main import get
    a,b,d,g=dinner_pair();before=get('gatherings',g['id']);write=menus.write
    def interrupt(conn,kind,value):
        if kind=='gatherings':raise RuntimeError('simulated write interruption')
        return write(conn,kind,value)
    with monkeypatch.context() as m:
        m.setattr(menus,'write',interrupt)
        import pytest
        with pytest.raises(RuntimeError):final_list(a,d,g)
    assert get('gatherings',g['id'])==before
    assert c.get(f"/api/gatherings/{g['id']}/shopping-list",headers=b).status_code==404
    shopping=buy_tomato(b,g,final_list(a,d,g))
    before=get('gatherings',g['id'])
    with monkeypatch.context() as m:
        m.setattr(menus,'write',interrupt)
        with pytest.raises(RuntimeError):final_list(a,d,g,servings=4,expected_revision=shopping['revision'],changes_confirmed=True)
    assert get('gatherings',g['id'])==before
    assert c.get(f"/api/gatherings/{g['id']}/shopping-list",headers=b).json()==shopping


def test_concurrent_menu_and_purchase_preserve_successful_writes():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    for same in (True,False):
        a,b,d,g=dinner_pair();s=final_list(a,d,g);path=f"/api/gatherings/{g['id']}"
        iid=next(i['id'] for i in s['items'] if i['name']=='西红柿');barrier=Barrier(2)
        payload={'dish_ids':[d['id']],'servings':2 if same else 4,'changes_confirmed':True,'expected_revision':s['revision']}
        def edit():
            barrier.wait();return c.post(path+'/final-menu',headers=a,json=payload)
        def purchase():
            barrier.wait();return c.put(path+'/shopping-list/'+iid,headers=b,json={'complete':True,'expected_revision':s['revision']})
        with ThreadPoolExecutor(2) as pool:
            f1=pool.submit(edit);f2=pool.submit(purchase);r1,r2=f1.result(),f2.result()
        assert sorted([r1.status_code,r2.status_code])==([200,200] if same else [200,409])
        fresh=c.get(path+'/shopping-list',headers=b).json()
        if r1.status_code==409:
            r1=c.post(path+'/final-menu',headers=a,json={**payload,'expected_revision':fresh['revision']});assert r1.status_code==200
        if r2.status_code==409:
            r2=c.put(path+'/shopping-list/'+iid,headers=b,json={'complete':True,'expected_revision':fresh['revision']});assert r2.status_code==200
        result=c.get(path+'/shopping-list',headers=b).json()
        item=next(i for i in result['items'] if i['id']==iid)
        assert item['complete'] and item['required']==(2 if same else 4)
        assert c.get(path,headers=a).json()['servings']==(2 if same else 4)


def test_legacy_shopping_and_removed_purchases_are_retained():
    from backend.main import get,save
    a,b,d,g=dinner_pair();path=f"/api/gatherings/{g['id']}";s=buy_tomato(b,g,final_list(a,d,g))
    s.pop('revision');s.pop('menu_version')
    for i in s['items']:
        for k in ('purchased_quantity','needs_review'):i.pop(k,None)
    save('shopping',s)
    legacy=final_list(a,d,g);assert legacy['revision']==0 and legacy['items']==s['items']
    # Decrease servings: purchased amount persists, with a separate new need.
    updated=final_list(a,d,g,servings=1,expected_revision=0,changes_confirmed=True)
    tomato=next(i for i in updated['items'] if i['name']=='西红柿')
    assert tomato['purchased_quantity']==1 and tomato['quantity']==0 and tomato['needs_review']
    other=c.post('/api/dishes',headers=a,json={'name':'煮鸡蛋','ingredients':[{'name':'鸡蛋','quantity':1,'unit':'个'}]}).json()
    stored=get('gatherings',g['id']);stored['dish_ids'].append(other['id']);save('gatherings',stored)
    result=c.post(path+'/final-menu',headers=a,json={'dish_ids':[other['id']],'expected_revision':updated['revision'],'changes_confirmed':True}).json()
    removed=next(i for i in result['items'] if i['id']==tomato['id'])
    assert removed['removed_from_menu'] and removed['complete'] and removed['purchased_quantity']==1 and removed['required']==0


def test_old_purchased_units_and_alias_rows_survive_real_edit():
    from backend.main import save,get
    h,_=login('旧清单');c.post('/api/families',headers=h,json={'name':'旧家庭'})
    d=c.post('/api/dishes',headers=h,json={'name':'番茄汤','ingredients':[{'name':'西红柿','quantity':100,'unit':'g'}]}).json()
    g=c.post('/api/gatherings',headers=h,json={'name':'晚饭','type':'daily','date':future_date(),'dish_ids':[d['id']]}).json()
    first=final_list(h,d,g)
    first['items']=[dict(id='old-one',name='番茄',unit='kg',quantity=.1,required=.1,available=0,complete=True),dict(id='old-two',name='西红柿',unit='g',quantity=50,required=50,available=0,complete=True)]
    save('shopping',first)
    result=final_list(h,d,g,servings=4,expected_revision=first['revision'],changes_confirmed=True)
    amounts={i['id']:i['purchased_quantity'] for i in result['items']}
    assert amounts=={'old-one':100,'old-two':50}
    assert all(i['unit']=='g' for i in result['items'])
    assert sum(i['required'] for i in result['items'])==200
