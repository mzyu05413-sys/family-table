import os, json, sqlite3, secrets, time
from datetime import date, datetime, timedelta
from pathlib import Path
from collections import defaultdict
import httpx
from fastapi import FastAPI, HTTPException, Depends, Header, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator
from .seed import dishes, fridge

DB=os.environ.get('DATABASE_PATH',str(Path(__file__).with_name('family.sqlite')))
DATA_DIR=Path(DB).resolve().parent
UPLOAD_DIR=DATA_DIR/'uploads'
UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
app=FastAPI(title='一起吃饭 API',version='3.0.0')
@app.middleware('http')
async def fresh_entry(request,call_next):
    response=await call_next(request)
    if request.url.path in ('/','/index.html') or request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='no-store'
    return response
app.add_middleware(CORSMiddleware,allow_origins=os.environ.get('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_methods=['*'],allow_headers=['*'])
def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with db() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id));
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid TEXT,expires REAL);
    CREATE TABLE IF NOT EXISTS votes(gid TEXT,did TEXT,uid TEXT,PRIMARY KEY(gid,did,uid));
    CREATE TABLE IF NOT EXISTS favorites(did TEXT,uid TEXT,created REAL,PRIMARY KEY(did,uid));''')
    c.execute('CREATE TABLE IF NOT EXISTS meal_responses(gid TEXT,uid TEXT,status TEXT,PRIMARY KEY(gid,uid))')
def allof(kind):
    with db() as c: return [json.loads(r['body']) for r in c.execute('SELECT body FROM records WHERE kind=?',(kind,))]
def get(kind,id):
    with db() as c: r=c.execute('SELECT body FROM records WHERE kind=? AND id=?',(kind,str(id))).fetchone()
    if not r: raise HTTPException(404,'记录不存在')
    return json.loads(r['body'])
def save(kind,obj):
    with db() as c: c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)',(kind,obj['id'],json.dumps(obj,ensure_ascii=False)))
    return obj

def refresh_builtin_dishes():
    """Refresh the original demo cookbook without changing user-created recipes."""
    templates={x['name']:x for x in dishes()}
    aliases={'西红柿炒鸡蛋':'番茄炒蛋','清蒸鱼':'清蒸鲈鱼'}
    legacy_names=set(templates)|set(aliases)|{'清炒时蔬'}
    current=allof('dishes')
    family_ids={x['family_id'] for x in current if x.get('name') in legacy_names and str(x.get('image','')).startswith('/static/food/')}
    for fid in family_ids:
        if any(x['id']==fid for x in allof('image_migrations')):continue
        family_dishes=[x for x in current if x.get('family_id')==fid]
        builtin=[x for x in family_dishes if x.get('name') in legacy_names and str(x.get('image','')).startswith('/static/food/')]
        if len(builtin)<4:
            continue
        present=set()
        for item in builtin:
            canonical=aliases.get(item['name'],item['name'])
            if canonical in templates:
                replacement={**item,'image':templates[canonical]['image']}
                save('dishes',replacement);present.add(canonical)
        for name,template in templates.items():
            if name not in present:
                save('dishes',{**template,'id':uid(),'family_id':fid})
        save('image_migrations',{'id':fid})
def uid(): return secrets.token_hex(8)
refresh_builtin_dishes()
def fail(ok,msg='没有操作权限',code=403):
    if not ok: raise HTTPException(code,msg)
def user(authorization: str=Header(default='')):
    with db() as c: r=c.execute('SELECT uid FROM sessions WHERE token=? AND expires>?',(authorization.removeprefix('Bearer '),time.time())).fetchone()
    fail(r is not None,'请先登录',401); return get('users',r['uid'])
def family(u):
    fail(bool(u.get('family_id')),'请先创建家庭',400); return get('families',u['family_id'])
def owner(u):
    f=family(u); fail(f['owner_id']==u['id']); return f
def gathering(gid,u,admin=False):
    g=get('gatherings',gid)
    fail((u['id'] in (g['creator_id'],g.get('chef_id')) and u.get('family_id')==g['family_id']) if admin else u['id'] in g['members'])
    return g
def public_user(u): return {**{k:v for k,v in u.items() if k!='openid'},'auth_kind':'demo' if u['openid'].startswith('demo:') else 'phone' if u['openid'].startswith('phone:') else 'wechat'}
@app.get('/api/auth/device-key')
def new_device_key():return {'key':secrets.token_urlsafe(32)}
class Login(BaseModel):
    code: str=''
    nickname: str=Field(default='小满',min_length=1,max_length=30)
    demo: bool=False
    device_key:str=Field(default='',max_length=100)
@app.post('/api/auth/login')
def login(data:Login):
    if data.demo:
        fail(os.environ.get('ENABLE_DEMO','1')=='1','体验登录已关闭')
        import hashlib
        fail(not data.device_key or len(data.device_key)>=32,'体验凭据无效',400)
        openid='demo:'+hashlib.sha256(data.device_key.encode()).hexdigest() if data.device_key else 'demo:'+uid()
    else:
        appid=os.environ.get('WX_APP_ID'); secret=os.environ.get('WX_APP_SECRET')
        fail(bool(appid and secret),'服务端尚未配置微信登录',503)
        try:
            r=httpx.get('https://api.weixin.qq.com/sns/jscode2session',params=dict(appid=appid,secret=secret,js_code=data.code,grant_type='authorization_code'),timeout=10).json()
        except Exception: raise HTTPException(502,'微信登录服务暂时不可用')
        fail(bool(r.get('openid')),'微信登录失败，请重试',401); openid=r['openid']
    u=next((u for u in allof('users') if u['openid']==openid),None)
    if not u: u=save('users',dict(id=uid(),openid=openid,nickname=data.nickname,family_id=None,dietary_note=''))
    token=secrets.token_urlsafe(32)
    with db() as c: c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,u['id'],time.time()+604800))
    return dict(token=token,user=public_user(u))
class DemoDevice(BaseModel):
    device_key:str=Field(min_length=32,max_length=100)
@app.post('/api/auth/demo-device')
def bind_demo(p:DemoDevice,u=Depends(user)):
    import hashlib
    fail(u['openid'].startswith('demo:'),'仅适用于体验账号',400)
    identity='demo:'+hashlib.sha256(p.device_key.encode()).hexdigest()
    fail(not any(x['id']!=u['id'] and x['openid']==identity for x in allof('users')),'此设备已关联其他体验账号',409)
    u['openid']=identity;save('users',u);return {'ok':True}
@app.get('/api/users/me')
def me(u=Depends(user)): return public_user(u)
class Profile(BaseModel):
    nickname:str=Field(min_length=1,max_length=30)
    dietary_note:str=Field(default='',max_length=300)
    avatar_url:str=Field(default='',max_length=500)
    allergies:list[str]=Field(default_factory=list,max_length=30)
    dislikes:list[str]=Field(default_factory=list,max_length=30)
    tastes:list[str]=Field(default_factory=list,max_length=30)
    role:str=Field(default='',max_length=20)
@app.put('/api/users/me')
def profile(p:Profile,u=Depends(user)):
    u.update(p.model_dump()); return public_user(save('users',u))
class FamilyInput(BaseModel):
    name:str=Field(min_length=1,max_length=40)
    demo:bool=False
@app.post('/api/families')
def create_family(p:FamilyInput,u=Depends(user)):
    fail(not u.get('family_id'),'你已经加入家庭',400)
    f=save('families',dict(id=uid(),name=p.name,owner_id=u['id'],members=[u['id']],invite=secrets.token_urlsafe(16)))
    u['family_id']=f['id'];save('users',u)
    if p.demo:
        for kind,items in [('dishes',dishes()),('fridge',fridge())]:
            for item in items:
                item['id']=uid(); item['family_id']=f['id'];save(kind,item)
    return f
@app.get('/api/families/current')
def current_family(u=Depends(user)):
    f=family(u);return {**f,'people':[public_user(get('users',i)) for i in f['members']]}
class Join(BaseModel):
    token:str
@app.post('/api/families/join')
def join_family(p:Join,u=Depends(user)):
    f=next((x for x in allof('families') if x['invite']==p.token),None)
    fail(f is not None,'邀请已失效',404);fail(not u.get('family_id') or u['family_id']==f['id'],'已属于其他家庭',400)
    if u['id'] not in f['members']:f['members'].append(u['id'])
    u['family_id']=f['id'];save('users',u);return save('families',f)
@app.delete('/api/families/members/{mid}')
def remove_member(mid:str,u=Depends(user)):
    f=owner(u);fail(mid!=u['id'],'不能移除家庭创建者',400);fail(mid in f['members'],'成员不存在',404)
    f['members'].remove(mid); m=get('users',mid);m['family_id']=None;save('users',m);return save('families',f)
@app.put('/api/families/admin/{mid}')
def transfer(mid:str,u=Depends(user)):
    f=owner(u);fail(mid in f['members'],'成员不存在',404);f['owner_id']=mid;return save('families',f)
class Ingredient(BaseModel):
    name:str=Field(min_length=1,max_length=40)
    quantity:float=Field(gt=0,le=100000)
    unit:str=Field(min_length=1,max_length=10)
    emoji:str='🥗'
    @model_validator(mode='after')
    def normalized(self):
        from .v2 import normalize
        n=normalize(self.model_dump());self.quantity=n['quantity'];self.unit=n['unit']
        if hasattr(self,'minimum'):self.minimum=n['minimum']
        return self
class Dish(BaseModel):
    name:str=Field(min_length=1,max_length=40)
    category:str='荤菜'
    taste:str='家常'
    cook_time:int=Field(default=20,gt=0,le=600)
    difficulty:str='简单'
    spicy_level:str='不辣'
    image:str='/static/food/tomato.jpg'
    description:str=Field(default='',max_length=1000)
    allergens:list[str]=[]
    ingredients:list[Ingredient]=Field(min_length=1)
    servings:int=Field(default=2,ge=1,le=50)
    tags:list[str]=Field(default_factory=lambda:['家常菜'],max_length=20)
class Fridge(Ingredient):
    quantity:float=Field(ge=0,le=100000)
    category:str='蔬菜'
    storage_type:str='冷藏'
    purchase_date:date|None=None
    expire_date:date|None=None
    note:str=Field(default='',max_length=500)
    minimum:float=Field(default=0,ge=0,le=100000)
@app.get('/api/dishes')
def list_dishes(u=Depends(user)):
    f=family(u);return [x for x in allof('dishes') if x['family_id']==f['id'] and not x.get('archived')]
@app.get('/api/dishes/preferences')
def dish_preferences(u=Depends(user)):
    f=family(u);valid={x['id'] for x in allof('dishes') if x['family_id']==f['id'] and not x.get('archived')}
    with db() as c:
        favorite_ids=[r['did'] for r in c.execute('SELECT did FROM favorites WHERE uid=?',(u['id'],)) if r['did'] in valid]
        frequencies={r['did']:r['amount'] for r in c.execute('SELECT did,COUNT(*) amount FROM votes WHERE uid=? GROUP BY did',(u['id'],)) if r['did'] in valid}
    return {'favorite_ids':favorite_ids,'frequencies':frequencies}
@app.post('/api/dishes/{did}/favorite')
def favorite_dish(did:str,u=Depends(user)):
    d=get('dishes',did);fail(d['family_id']==family(u)['id'])
    with db() as c:c.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?)',(did,u['id'],time.time()))
    return {'ok':True}
@app.delete('/api/dishes/{did}/favorite')
def unfavorite_dish(did:str,u=Depends(user)):
    d=get('dishes',did);fail(d['family_id']==family(u)['id'])
    with db() as c:c.execute('DELETE FROM favorites WHERE did=? AND uid=?',(did,u['id']))
    return {'ok':True}
@app.post('/api/uploads/dish-image')
async def upload_dish_image(image:UploadFile=File(...),u=Depends(user)):
    family(u)
    data=await image.read(5*1024*1024+1)
    fail(len(data)<=5*1024*1024,'图片不能超过 5MB',413)
    signatures=[(b'\xff\xd8\xff','jpg'),(b'\x89PNG\r\n\x1a\n','png'),(b'RIFF','webp')]
    ext=next((ext for signature,ext in signatures if data.startswith(signature)),None)
    fail(ext is not None,'只支持 JPG、PNG 或 WebP 图片',415)
    if ext=='webp':fail(data[8:12]==b'WEBP','无效的 WebP 图片',415)
    name=f'{secrets.token_hex(16)}.{ext}'
    (UPLOAD_DIR/name).write_bytes(data)
    return {'url':'/uploads/'+name}
@app.post('/api/dishes')
def add_dish(p:Dish,u=Depends(user)):
    f=owner(u);return save('dishes',dict(**p.model_dump(),id=uid(),family_id=f['id']))
@app.put('/api/dishes/{did}')
def edit_dish(did:str,p:Dish,u=Depends(user)):
    f=family(u);d=get('dishes',did);fail(d['family_id']==f['id']);fail(not d.get('archived'),'菜品已删除',404);return save('dishes',dict(**p.model_dump(),id=did,family_id=f['id']))
@app.delete('/api/dishes/{did}')
def delete_dish(did:str,u=Depends(user)):
    f=family(u);d=get('dishes',did);fail(d['family_id']==f['id'])
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        meals=[json.loads(r['body']) for r in c.execute("SELECT body FROM records WHERE kind='gatherings'")]
        for g in meals:
            if g['status']=='voting' and did in g['dish_ids']:
                g['dish_ids']=[i for i in g['dish_ids'] if i!=did]
                c.execute("UPDATE meal_responses SET status='pending' WHERE gid=? AND uid IN (SELECT uid FROM votes WHERE gid=? AND did=?)",(g['id'],g['id'],did))
                c.execute('DELETE FROM votes WHERE gid=? AND did=?',(g['id'],did))
                c.execute("UPDATE records SET body=? WHERE kind='gatherings' AND id=?",(json.dumps(g,ensure_ascii=False),g['id']))
        d['archived']=True
        c.execute("UPDATE records SET body=? WHERE kind='dishes' AND id=?",(json.dumps(d,ensure_ascii=False),did))
        c.execute('DELETE FROM favorites WHERE did=?',(did,))
        for row in c.execute("SELECT id,body FROM records WHERE kind='weekplans'").fetchall():
            plan=json.loads(row['body'])
            if plan.get('family_id')==f['id']:
                plan['days']={day:[i for i in ids if i!=did] for day,ids in plan['days'].items()}
                c.execute("UPDATE records SET body=? WHERE kind='weekplans' AND id=?",(json.dumps(plan,ensure_ascii=False),row['id']))
    return {'ok':True}
@app.get('/api/fridge')
def list_fridge(u=Depends(user)):
    f=family(u);return [x for x in allof('fridge') if x['family_id']==f['id']]
@app.post('/api/fridge')
def add_fridge(p:Fridge,u=Depends(user)):
    f=owner(u);return save('fridge',dict(**p.model_dump(mode='json'),id=uid(),family_id=f['id']))
@app.put('/api/fridge/{iid}')
def edit_fridge(iid:str,p:Fridge,u=Depends(user)):
    f=owner(u);item=get('fridge',iid);fail(item['family_id']==f['id']);return save('fridge',dict(**p.model_dump(mode='json'),id=iid,family_id=f['id']))
@app.delete('/api/fridge/{iid}')
def delete_fridge(iid:str,u=Depends(user)):
    f=owner(u);item=get('fridge',iid);fail(item['family_id']==f['id'])
    with db() as c:c.execute('DELETE FROM records WHERE kind=? AND id=?',('fridge',iid))
    return {'ok':True}
class Gathering(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    type:str=Field(pattern='^(daily|family|friend|birthday|festival)$')
    date:str=Field(min_length=10,max_length=30)
    meal_type:str=Field(default='',pattern='^(|lunch|dinner)$')
    order_deadline:str=Field(default='',max_length=30)
    location:str=Field(default='我们家',max_length=100)
    description:str=Field(default='',max_length=1000)
    dish_ids:list[str]=Field(min_length=1)
    member_ids:list[str]=[]
    chef_id:str=''
    allow_duplicate:bool=False
    allow_invites:bool=False
    birthday_person:str=''
    birthday_date:str=''
    cake:bool=True
    cake_note:str=''
    blessing:str=''
    festival:str='中秋'
    servings:int=Field(default=2,ge=1,le=100)
    @model_validator(mode='after')
    def deadline_before_meal(self):
        try:
            meal=datetime.fromisoformat(self.date)
            deadline=datetime.fromisoformat(self.order_deadline) if self.order_deadline else meal-timedelta(hours=1)
            if meal.tzinfo or deadline.tzinfo or not datetime.now() < deadline < meal:
                raise ValueError()
        except ValueError:
            raise ValueError('请设置未来的时间，且点餐截止时间必须早于开饭时间')
        self.date=meal.isoformat(' ',timespec='minutes')
        self.meal_type=self.meal_type or ('lunch' if meal.hour<15 else 'dinner')
        self.order_deadline=deadline.isoformat(' ',timespec='minutes')
        return self
@app.post('/api/gatherings')
def create_gathering(p:Gathering,u=Depends(user)):
    f=family(u)
    for did in p.dish_ids:
        d=get('dishes',did);fail(d['family_id']==f['id']);fail(not d.get('archived'),'候选菜中有已删除的菜品，请刷新后重试',409)
    for mid in p.member_ids:fail(mid in f['members'])
    chef=p.chef_id or u['id'];fail(chef in f['members'],'主厨必须是家庭成员',400)
    result=dict(**p.model_dump(),id=uid(),family_id=f['id'],creator_id=u['id'],members=list(set([u['id'],chef]+p.member_ids)),invite=secrets.token_urlsafe(20),final_ids=[],status='voting')
    result['chef_id']=chef
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing=[json.loads(r['body']) for r in c.execute("SELECT body FROM records WHERE kind='gatherings'")]
        duplicate=next((g for g in existing if g['family_id']==f['id'] and g['date'][:10]==p.date[:10] and g.get('meal_type', 'lunch' if int(g['date'][11:13])<15 else 'dinner')==p.meal_type and g['status'] in ('voting','confirmed')),None)
        fail(not duplicate or p.allow_duplicate,'当天这餐已有安排，请进入已有餐次，或明确选择另建一场',409)
        c.execute('INSERT INTO records VALUES(?,?,?)',('gatherings',result['id'],json.dumps(result,ensure_ascii=False)))
    return result

@app.put('/api/gatherings/{gid}')
def edit_gathering(gid:str,p:Gathering,u=Depends(user)):
    g=gathering(gid,u,True);f=family(u)
    fail(g['status']=='voting','已确定的聚餐请通过最终菜单调整菜品',409)
    fail(datetime.now()<datetime.fromisoformat(g.get('order_deadline') or g['date']),'点餐已截止，不能修改候选菜',409)
    for did in p.dish_ids:
        d=get('dishes',did);fail(d['family_id']==f['id']);fail(not d.get('archived'),'候选菜中有已删除的菜品，请刷新后重试',409)
    for mid in p.member_ids:fail(mid in f['members'])
    fail(not p.chef_id or p.chef_id in f['members'],'主厨必须是家庭成员',400)
    g.update(p.model_dump());g['chef_id']=p.chef_id or g['creator_id'];g['members']=list(set(g['members']+p.member_ids+[g['chef_id']]))
    with db() as c:
        for row in c.execute('SELECT did FROM votes WHERE gid=?',(gid,)).fetchall():
            if row['did'] not in p.dish_ids:
                c.execute("UPDATE meal_responses SET status='pending' WHERE gid=? AND uid IN (SELECT uid FROM votes WHERE gid=? AND did=?)",(gid,gid,row['did']))
                c.execute('DELETE FROM votes WHERE gid=? AND did=?',(gid,row['did']))
    return save('gatherings',g)

@app.get('/api/gatherings')
def gatherings(u=Depends(user)):
    result=[]
    for x in allof('gatherings'):
        if u['id'] in x['members']:
            x['responses']=meal_responses(x['id'])
            if x['creator_id']!=u['id'] and not x['allow_invites']:x.pop('invite',None)
            result.append(x)
    return result
@app.post('/api/gatherings/join')
def join_gathering(p:Join,u=Depends(user)):
    g=next((x for x in allof('gatherings') if x['invite']==p.token),None)
    fail(g is not None,'邀请已失效',404)
    fail(g['status'] not in ('completed','cancelled') and g['type']!='daily','本次点餐不接受邀请',409)
    if u['id'] not in g['members']:g['members'].append(u['id'])
    return save('gatherings',g)
@app.get('/api/gatherings/{gid}')
def detail(gid:str,u=Depends(user)):
    gathering(gid,u)
    from .menus import read
    with db() as c:
        c.execute('BEGIN')
        g=read(c,'gatherings',gid)
        votes=[dict(x) for x in c.execute('SELECT * FROM votes WHERE gid=?',(gid,))]
        row=c.execute("SELECT body FROM records WHERE kind='shopping' AND id=?",(gid,)).fetchone()
        revision=json.loads(row['body']).get('revision',0) if row else 0
    result={**g,'shopping_revision':revision,'responses':meal_responses(gid),'dishes':[get('dishes',i) for i in g['dish_ids']],'people':[public_user(get('users',i)) for i in g['members']],'votes':votes}
    if g.get('menu_snapshot'):
        snapshots={d['id']:d for d in g['menu_snapshot']}
        result['dishes']=[snapshots.get(d['id'],d) for d in result['dishes']]
    if g['creator_id']!=u['id'] and not g['allow_invites']:result.pop('invite',None)
    return result
def meal_responses(gid):
    with db() as c:return {r['uid']:r['status'] for r in c.execute('SELECT uid,status FROM meal_responses WHERE gid=?',(gid,))}

def open_ballot(c,gid,u):
    row=c.execute("SELECT body FROM records WHERE kind='gatherings' AND id=?",(gid,)).fetchone()
    fail(row is not None,'餐次不存在',404)
    g=json.loads(row['body'])
    fail(u['id'] in g['members'])
    fail(g['status']=='voting','菜单已确定或本次点餐已结束',409)
    fail(datetime.now()<datetime.fromisoformat(g.get('order_deadline') or g['date']),'点餐已截止',409)
    return g

class MealResponse(BaseModel):
    status:str=Field(pattern='^(submitted|skipped|pending)$')

@app.put('/api/gatherings/{gid}/response')
def respond(gid:str,p:MealResponse,u=Depends(user)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');open_ballot(c,gid,u)
        if p.status=='submitted':
            fail(c.execute('SELECT 1 FROM votes WHERE gid=? AND uid=?',(gid,u['id'])).fetchone() is not None,'请先选择至少一道菜',400)
        if p.status=='skipped':c.execute('DELETE FROM votes WHERE gid=? AND uid=?',(gid,u['id']))
        c.execute('INSERT OR REPLACE INTO meal_responses VALUES(?,?,?)',(gid,u['id'],p.status))
    return {'status':p.status}

@app.post('/api/gatherings/{gid}/votes/{did}')
def vote(gid:str,did:str,u=Depends(user)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');g=open_ballot(c,gid,u)
        fail(did in g['dish_ids'],'该菜不在本次聚餐中',400)
        changed=c.execute('INSERT OR IGNORE INTO votes VALUES(?,?,?)',(gid,did,u['id'])).rowcount
        if changed:c.execute('INSERT OR REPLACE INTO meal_responses VALUES(?,?,?)',(gid,u['id'],'pending'))
    return {'ok':True}
@app.delete('/api/gatherings/{gid}/votes/{did}')
def unvote(gid:str,did:str,u=Depends(user)):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');open_ballot(c,gid,u)
        changed=c.execute('DELETE FROM votes WHERE gid=? AND did=? AND uid=?',(gid,did,u['id'])).rowcount
        if changed:c.execute('INSERT OR REPLACE INTO meal_responses VALUES(?,?,?)',(gid,u['id'],'pending'))
    return {'ok':True}
def calculate(g,ids):
    from .menus import calculate as calculate_menu
    with db() as c:return calculate_menu(c,g,[get('dishes',i) for i in ids])
class FinalMenu(BaseModel):
    dish_ids:list[str]=Field(min_length=1)
    servings:int|None=Field(default=None,ge=1,le=100)
    expected_revision:int|None=Field(default=None,ge=0)
    allergy_confirmed:bool=False
    changes_confirmed:bool=False
@app.post('/api/gatherings/{gid}/final-menu/preview')
def preview_final(gid:str,p:FinalMenu,u=Depends(user)):
    from .menus import prepare,read
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        original=read(c,'gatherings',gid)
        g,shopping,changes,same=prepare(c,gid,p,u)
        old={d['id']:d['name'] for d in original.get('menu_snapshot',[])}
        new={d['id']:d['name'] for d in g.get('menu_snapshot',[])}
        return dict(changes=changes,added_dishes=[new[i] for i in new.keys()-old.keys()],
                    removed_dishes=[old[i] for i in old.keys()-new.keys()],
                    before_servings=original.get('servings',2),servings=g.get('servings',2),
                    items=shopping['items'],revision=shopping['revision'] if same else shopping['revision']-1,unchanged=same)
@app.post('/api/gatherings/{gid}/final-menu')
def final(gid:str,p:FinalMenu,u=Depends(user)):
    from .menus import prepare,write,read
    from .v2 import conflicts
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        g,shopping,changes,same=prepare(c,gid,p,u)
        if same:return shopping
        fail(g['status']!='confirmed' or p.changes_confirmed,'请先预览菜单变化并确认保存',409)
        warnings=conflicts(g['menu_snapshot'],[read(c,'users',i) for i in g['members']])
        fail(p.allergy_confirmed or not any(x['severity']=='allergy' for x in warnings),'菜单存在过敏冲突，请再次确认后提交',409)
        g['status']='confirmed'
        write(c,'shopping',shopping)
        write(c,'gatherings',g)
        return shopping
@app.get('/api/gatherings/{gid}/shopping-list')
def shopping(gid:str,u=Depends(user)):
    gathering(gid,u);s=get('shopping',gid);s.setdefault('revision',0);return s
class Complete(BaseModel):
    complete:bool
    expected_revision:int|None=Field(default=None,ge=0)
@app.put('/api/gatherings/{gid}/shopping-list/{iid}')
def complete(gid:str,iid:str,p:Complete,u=Depends(user)):
    g=gathering(gid,u);fail(u.get('family_id')==g['family_id'],'仅家庭成员可修改采购清单')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        g=json.loads(c.execute("SELECT body FROM records WHERE kind='gatherings' AND id=?",(gid,)).fetchone()['body'])
        r=c.execute("SELECT body FROM records WHERE kind='shopping' AND id=?",(gid,)).fetchone();fail(r is not None,'清单不存在',404)
        s=json.loads(r['body'])
        from .menus import check_revision
        check_revision(s,p.expected_revision)
        item=next((x for x in s['items'] if x['id']==iid),None);fail(item is not None,'条目不存在',404)
        fail(g['status']=='confirmed' and not item.get('stocked'),'已入库或结束的清单不能修改',409)
        item['complete']=p.complete
        item['purchased_quantity']=max(item.get('purchased_quantity',0),item['quantity']) if p.complete else 0
        item['needs_review']=False
        s['revision']=s.get('revision',0)+1
        c.execute("UPDATE records SET body=? WHERE kind='shopping' AND id=?",(json.dumps(s,ensure_ascii=False),gid))
    return s
class Message(BaseModel):
    content:str=Field(min_length=1,max_length=500)
@app.get('/api/gatherings/{gid}/messages')
def messages(gid:str,u=Depends(user)):
    gathering(gid,u);return [x for x in allof('messages') if x['gid']==gid]
@app.post('/api/gatherings/{gid}/messages')
def message(gid:str,p:Message,u=Depends(user)):
    gathering(gid,u);fail(bool(p.content.strip()),'留言不能为空',400)
    return save('messages',dict(id=uid(),gid=gid,uid=u['id'],nickname=u['nickname'],content=p.content.strip(),created_at=time.time()))
@app.get('/api/health')
def health():return {'status':'ok'}

@app.get('/api/version')
def version():
    path=Path(__file__).with_name('build-info.json')
    return json.loads(path.read_text()) if path.exists() else {'version':'3.0.0','date':'未知','commit':'未知'}

@app.get('/api/dishes/{did}')
def dish_detail(did:str,u=Depends(user)):
    d=get('dishes',did);fail(d['family_id']==family(u)['id']);return d

from .v2 import register
register(app,globals())
from .discovery import register_discovery
register_discovery(app,globals())
from .weather import register_weather
register_weather(app,user)

# Serve the built H5 client in a single-process local deployment.
from fastapi.staticfiles import StaticFiles
app.mount('/uploads',StaticFiles(directory=str(UPLOAD_DIR)),name='uploads')
web_root=Path(__file__).resolve().parent.parent/'dist'/'build'/'h5'
if web_root.exists():app.mount('/',StaticFiles(directory=str(web_root),html=True),name='web')
