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
    assert c.put(f'/api/gatherings/{gid}/shopping-list/{missing["id"]}',headers=h,json={'complete':True}).status_code==200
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
