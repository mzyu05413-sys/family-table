from datetime import datetime, timedelta
from tests.test_workflow import c, login
from backend.main import get, save

def meal():
    host, hid = login('主厨')
    guest, uid = login('家人')
    family = c.post('/api/families', headers=host, json={'name':'每日餐桌', 'demo':True}).json()
    c.post('/api/families/join', headers=guest, json={'token':family['invite']})
    dishes = c.get('/api/dishes', headers=host).json()
    now = datetime.now()
    g = c.post('/api/gatherings', headers=host, json={
        'name':'全家晚餐','type':'daily','date':(now+timedelta(days=1)).strftime('%Y-%m-%d 18:30'),
        'dish_ids':[d['id'] for d in dishes[:2]],'member_ids':[uid]
    }).json()
    return host, guest, hid, uid, g

def test_submit_skip_reopen_and_vote_idempotence():
    host, guest, hid, uid, g = meal()
    path = f"/api/gatherings/{g['id']}"
    vote = path + '/votes/' + g['dish_ids'][0]
    assert c.put(path+'/response', headers=guest, json={'status':'submitted'}).status_code == 400
    assert c.post(vote, headers=guest).status_code == 200
    for _ in range(2):
        assert c.put(path+'/response', headers=guest, json={'status':'submitted'}).status_code == 200
    c.post(vote, headers=guest) # Retry of the same vote does not reopen a submitted ballot.
    assert c.get(path,headers=guest).json()['responses'][uid] == 'submitted'
    c.post(path+'/votes/'+g['dish_ids'][1],headers=guest)
    assert c.get(path,headers=guest).json()['responses'][uid] == 'pending'
    c.post(vote,headers=host)
    c.put(path+'/response',headers=host,json={'status':'submitted'})
    c.put(path+'/response',headers=guest,json={'status':'skipped'})
    detail = c.get(path,headers=host).json()
    assert detail['responses'] == {hid:'submitted',uid:'skipped'}
    assert all(v['uid'] != uid for v in detail['votes'])
    assert len(detail['votes']) == 1
    c.put(path+'/response',headers=guest,json={'status':'pending'})
    assert c.get('/api/gatherings',headers=guest).json()[0]['responses'][uid] == 'pending'
    c.post(path+'/final-menu',headers=host,json={'dish_ids':g['dish_ids']})
    assert c.put(path+'/response',headers=guest,json={'status':'skipped'}).status_code == 409

def test_response_permission_deadline_and_removed_dish():
    host, guest, _, uid, g = meal()
    outsider,_=login('其他人')
    path=f"/api/gatherings/{g['id']}"
    assert c.put(path+'/response',headers=outsider,json={'status':'skipped'}).status_code == 403
    assert c.put(path+'/response',json={'status':'skipped'}).status_code == 401
    assert c.put(path+'/response',headers=guest,json={'status':'invalid'}).status_code == 422
    c.post(path+'/votes/'+g['dish_ids'][0],headers=guest)
    c.put(path+'/response',headers=guest,json={'status':'submitted'})
    c.delete('/api/dishes/'+g['dish_ids'][0],headers=host)
    assert c.get(path,headers=guest).json()['responses'][uid] == 'pending'
    g=get('gatherings',g['id']);g['order_deadline']='2000-01-01 12:00';save('gatherings',g)
    assert c.put(path+'/response',headers=guest,json={'status':'skipped'}).status_code == 409
