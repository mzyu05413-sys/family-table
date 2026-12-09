"""Menu and shopping-list mutations share a single SQLite transaction."""
import json
import secrets
from collections import defaultdict
from fastapi import HTTPException
from .ingredients import key, normalize, usable, batches, canonical, FACTORS

def read(c, kind, id):
    row = c.execute('SELECT body FROM records WHERE kind=? AND id=?', (kind, id)).fetchone()
    if not row: raise HTTPException(404, '记录不存在')
    return json.loads(row['body'])

def write(c, kind, value):
    c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)', (kind, value['id'], json.dumps(value, ensure_ascii=False)))

def check_revision(value, expected):
    if expected is None or expected != value.get('revision', 0):
        raise HTTPException(409, '清单已更新，请刷新后核对并重试')

def calculate(c, g, dishes):
    stock = defaultdict(float)
    units = defaultdict(set)
    for batch in batches(c, g['family_id']):
        if usable(batch):
            stock[key(batch)] += normalize(batch)['quantity']
            units[canonical(batch['name'])].add(key(batch)[1])
    needs = {}
    for dish in dishes:
        for original in dish['ingredients']:
            item = normalize(original); k = key(item)
            if k not in needs: needs[k] = {**item, 'quantity': 0}
            needs[k]['quantity'] += item['quantity'] * g.get('servings', 2) / dish.get('servings', 2)
            units[k[0]].add(k[1])
    return [{**item, 'required': round(item['quantity'], 4), 'available': round(stock[k], 4),
             'quantity': max(0, round(item['quantity'] - stock[k], 4)),
             'unit_warning': '同种食材存在不可换算的单位，请分别核对' if len(units[k[0]]) > 1 else ''}
            for k, item in needs.items()]

def reconcile(old, calculated):
    previous = defaultdict(list)
    for original in old.get('items', []):
        item = normalize(original)
        factor = FACTORS.get(original['unit'], (original['unit'], 1))[1]
        for field in ('required', 'available', 'purchased_quantity'):
            if field in original: item[field] = round(original[field] * factor, 4)
        previous[key(item)].append(item)
    items, changes = [], []
    for item in calculated:
        matches = previous.get(key(item), [])
        prior = matches.pop(0) if matches else None
        if prior:
            item = {**item, 'name': prior['name']}
            # A previously purchased amount is a fact, even if demand changes.
            bought = prior.get('purchased_quantity', prior['quantity'] if prior.get('complete') else 0)
            changed = any(prior.get(field) != item.get(field) for field in ('required', 'quantity'))
            merged = {**prior, **item, 'id': prior['id'], 'removed_from_menu': False}
            merged.update(purchased_quantity=bought, needs_review=bool(prior.get('needs_review') or (prior.get('complete') and changed)))
            if changed: changes.append(dict(kind='changed', name=item['name'], unit=item['unit'], before=prior['required'], after=item['required'], purchased=bought, needed=item['quantity']))
        else:
            merged = dict(**item, id=secrets.token_hex(8), complete=False, stocked=False, purchased_quantity=0, needs_review=False, removed_from_menu=False)
            changes.append(dict(kind='added', name=item['name'], unit=item['unit'], before=0, after=item['required'], purchased=0, needed=item['quantity']))
        items.append(merged)
    for prior in (item for group in previous.values() for item in group):
        bought = prior.get('purchased_quantity', prior['quantity'] if prior.get('complete') else 0)
        changes.append(dict(kind='removed', name=prior['name'], unit=prior['unit'], before=prior['required'], after=0, purchased=bought, needed=0))
        if prior.get('complete'):
            items.append({**prior, 'required': 0, 'quantity': 0, 'purchased_quantity': bought, 'removed_from_menu': True, 'needs_review': True})
    return items, changes

def prepare(c, gid, p, user):
    g = read(c, 'gatherings', gid)
    if user['id'] not in (g['creator_id'], g.get('chef_id')) or user.get('family_id') != g['family_id']:
        raise HTTPException(403, '没有操作权限')
    if g['status'] not in ('voting', 'confirmed'): raise HTTPException(409, '本次点餐已结束')
    ids = sorted(set(p.dish_ids))
    if not set(ids) <= set(g['dish_ids']): raise HTTPException(400, '菜单包含无效菜品')
    servings = p.servings if p.servings is not None else g.get('servings', 2)
    row = c.execute("SELECT body FROM records WHERE kind='shopping' AND id=?", (gid,)).fetchone()
    old = json.loads(row['body']) if row else {'id': gid, 'items': [], 'revision': 0}
    old.setdefault('revision', 0)
    if g['status'] == 'confirmed' and set(g['final_ids']) == set(ids) and servings == g.get('servings', 2):
        return g, old, [], True
    check_revision(old, p.expected_revision if p.expected_revision is not None else (0 if g['status']=='voting' else None))
    if any(i.get('stocked') for i in old['items']): raise HTTPException(409, '已有采购食材入库，请保留本次菜单')
    saved = {d['id']: d for d in g.get('menu_snapshot', [])}
    dishes = [saved[i] if i in saved else read(c, 'dishes', i) for i in ids]
    g.update(final_ids=ids, servings=servings, menu_snapshot=dishes)
    items, changes = reconcile(old, calculate(c, g, dishes))
    g['menu_version'] = g.get('menu_version', 0) + 1
    shopping = dict(id=gid, items=items, revision=old['revision'] + 1, menu_version=g['menu_version'])
    return g, shopping, changes, False
