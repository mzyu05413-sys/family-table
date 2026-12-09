from concurrent.futures import ThreadPoolExecutor
from tests.test_workflow import c, login


def test_discovery_import_member_retry_and_family_isolation():
    h,_=login('发现主厨');m,_=login('发现家人');other,_=login('另一家');guest,_=login('未加入家庭')
    f=c.post('/api/families',headers=h,json={'name':'发现之家'}).json()
    c.post('/api/families/join',headers=m,json={'token':f['invite']})
    c.post('/api/families',headers=other,json={'name':'另一个家'})
    assert c.get('/api/discovery/recipes').status_code==401
    assert c.get('/api/discovery/recipes',headers=guest).status_code==400
    recipes=c.get('/api/discovery/recipes',headers=m).json()
    assert len(recipes)==16 and all(r['steps'] and r['ingredients'] and r['servings']==2 for r in recipes)
    recipe=next(r for r in recipes if r['name']=='番茄炒蛋')
    path=f'/api/discovery/recipes/{recipe["id"]}/import'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda headers:c.post(path,headers=headers).json(),[h,m]))
    assert sum(r['created'] for r in results)==1
    assert results[0]['dish']['id']==results[1]['dish']['id']
    assert '做法：' in results[0]['dish']['description']
    assert c.post(path,headers=m).json()['created'] is False
    assert len(c.get('/api/dishes',headers=h).json())==1
    assert c.get('/api/dishes',headers=other).json()==[]
    assert c.post(path,headers=other).json()['dish']['id']!=results[0]['dish']['id']
    assert c.post('/api/discovery/recipes/unknown/import',headers=m).status_code==404
    assert c.post(path,headers=guest).status_code==400
    assert c.delete('/api/dishes/'+results[0]['dish']['id'],headers=m).status_code==200
    assert c.post(path,headers=m).json()['created'] is True


def test_discovery_preserves_existing_family_recipe():
    h,_=login('保留家常味');c.post('/api/families',headers=h,json={'name':'保留','demo':True})
    old=next(d for d in c.get('/api/dishes',headers=h).json() if d['name']=='番茄炒蛋')
    r=c.post('/api/discovery/recipes/home-4/import',headers=h).json()
    assert r['created'] is False and r['dish']==old
