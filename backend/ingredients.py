"""Shared ingredient identity, units, batch availability and placement rules."""
from datetime import date
import json
from pathlib import Path
from fastapi import HTTPException

RULES = json.loads(Path(__file__).with_name('ingredient_rules.json').read_text())
ALIASES, FACTORS = RULES['aliases'], RULES['units']
CATEGORIES, STORAGE = RULES['categories'], RULES['storage']

def canonical(name):
    name = name.strip()
    return ALIASES.get(name, name)

def normalize(item):
    result = dict(item)
    unit, factor = FACTORS.get(result['unit'], (result['unit'], 1))
    result.update(unit=unit, quantity=round(result['quantity'] * factor, 4))
    if 'minimum' in result: result['minimum'] = round(result['minimum'] * factor, 4)
    return result

def key(item):
    return canonical(item['name']), normalize(item)['unit']

def usable(item):
    return item['quantity'] > 0 and (not item.get('expire_date') or item['expire_date'] >= str(date.today()))

def expiring(item):
    return bool(usable(item) and item.get('expire_date') and 0 <= (date.fromisoformat(item['expire_date'])-date.today()).days <= 3)

def batches(c, fid):
    return [i for r in c.execute("SELECT body FROM records WHERE kind='fridge'") if (i := json.loads(r['body']))['family_id'] == fid]

def records(c, kind):
    return [json.loads(r['body']) for r in c.execute('SELECT body FROM records WHERE kind=?', (kind,))]

def placement_options(c, fid, names):
    stock = batches(c, fid)
    preferences = {p['name']: p for p in records(c, 'ingredient_settings') if p['family_id'] == fid}
    result = []
    for name in {canonical(n): n for n in reversed(names)}.values():
        standard = canonical(name)
        saved = preferences.get(standard)
        pairs = {(i.get('category'), i.get('storage_type')) for i in stock if canonical(i['name']) == standard}
        pairs = {p for p in pairs if p[0] in CATEGORIES and p[1] in STORAGE}
        chosen = (saved['category'], saved['storage_type']) if saved else next(iter(pairs)) if len(pairs) == 1 else None
        result.append(dict(name=name, canonical_name=standard, category=chosen[0] if chosen else '', storage_type=chosen[1] if chosen else '', needs_choice=chosen is None))
    return result

def resolve_placements(c, fid, names, choices):
    options = placement_options(c, fid, names)
    selected = {canonical(p['name']): p for p in choices}
    result = {}
    for option in options:
        name = option['canonical_name']
        chosen = selected.get(name) or (option if not option['needs_choice'] else None)
        if not chosen:
            raise HTTPException(409, f"请先为{option['name']}选择分类和存放位置")
        if chosen.get('category') not in CATEGORIES or chosen.get('storage_type') not in STORAGE:
            raise HTTPException(422, '分类或存放位置无效')
        result[name] = {k: chosen[k] for k in ('category', 'storage_type')}
        if name in selected:
            record = dict(id=f'{fid}:{name}', family_id=fid, name=name, **result[name])
            c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)', ('ingredient_settings', record['id'], json.dumps(record, ensure_ascii=False)))
    return result
