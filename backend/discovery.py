"""Curated household recipes; imports are family-scoped and retry-safe."""
import json
from fastapi import Depends, HTTPException
from .seed import dishes

STEPS = [
    ['五花肉切块，冷水下锅焯去浮沫，捞出沥干。','小火煸出部分油脂，加入八角、生抽和没过肉的热水。','小火焖约 45 分钟至肉熟软，再开盖收汁。'],
    ['青椒去蒂去籽、擦干，大蒜切末。','干锅小火煎青椒，轻压并翻面至表皮起皱。','加入蒜末、生抽和少量水，翻炒至青椒熟透。'],
    ['土豆切细丝，清水冲洗淀粉后沥干；干辣椒剪段。','热油炒香辣椒，加入土豆丝大火翻炒。','加醋和盐，炒至土豆丝熟而脆。'],
    ['西红柿切块，鸡蛋打散。','热锅放油，倒入蛋液炒至凝固后盛出。','炒软西红柿，倒回鸡蛋，加盐翻炒均匀。'],
    ['鸡翅划刀，冷水下锅焯水后沥干。','平底锅煎至两面金黄，加入生抽和可乐至基本没过鸡翅。','小火焖至鸡翅熟透，开盖收汁，避免烧焦。'],
    ['生菜洗净沥干，大蒜切末。','热锅放油，小火炒香蒜末。','加入生菜炒软，加盐调味，立即盛出。'],
    ['排骨冷水下锅焯水，捞出沥干。','热油小火融化冰糖，下排骨翻匀，加入醋、生抽和没过排骨的热水。','小火炖至排骨熟软，开盖收汁，加盐调味。'],
    ['排骨冷水下锅焯去浮沫，玉米切段。','排骨与玉米放入汤锅，加水没过食材。','煮开后小火炖约 50 分钟，确认排骨熟透后加盐。'],
    ['鲈鱼去鳞去内脏洗净，表面划刀，铺上姜丝。','水烧开后上锅蒸，按鱼的大小蒸至鱼肉完全熟透。','倒去蒸出的水，铺葱丝，淋生抽和烧热的油。'],
    ['鸡蛋打散，西红柿切块。','热油炒熟鸡蛋盛出，西红柿炒软后加水煮开。','放入面条煮熟，倒回鸡蛋，加盐调味。'],
]

def catalog():
    result = dishes()
    extras = {
        0: [('食用油',5,'ml'),('盐',2,'g')],
        2: [('食用油',15,'ml'),('盐',2,'g')],
        5: [('盐',2,'g')],
        6: [('食用油',10,'ml'),('生抽',15,'ml'),('盐',2,'g')],
        8: [('姜',10,'g'),('食用油',10,'ml')],
        9: [('食用油',15,'ml'),('盐',2,'g')],
    }
    for i, d in enumerate(result):
        d.update(id=f'home-{i+1}', servings=2, tags=['家常菜'], steps=STEPS[i])
        d['ingredients'] += [dict(name=n,quantity=q,unit=u,emoji='🧂') for n,q,u in extras.get(i,[])]
        d['allergens'] = (['鸡蛋'] if any(x['name']=='鸡蛋' for x in d['ingredients']) else []) + (['鱼'] if i==8 else []) + (['大豆','小麦'] if any(x['name']=='生抽' for x in d['ingredients']) else [])
    more = [
        ('黄瓜炒鸡蛋','素菜',15,'🥒',[('黄瓜',1,'根'),('鸡蛋',3,'个'),('食用油',15,'ml'),('盐',2,'g')],['黄瓜洗净切片，鸡蛋打散。','热油炒熟鸡蛋盛出。','炒熟黄瓜，倒回鸡蛋，加盐翻匀。'],['鸡蛋']),
        ('香菇豆腐煲','素菜',25,'🍄',[('香菇',150,'g'),('豆腐',300,'g'),('生抽',15,'ml'),('食用油',10,'ml')],['香菇洗净切片，豆腐切块。','热油炒香香菇，加入豆腐、生抽和半碗水。','小火焖至食材熟透，轻推拌匀后收汁。'],['大豆','小麦']),
        ('紫菜蛋花汤','汤',10,'🥣',[('紫菜',5,'g'),('鸡蛋',2,'个'),('盐',2,'g'),('香油',3,'ml')],['鸡蛋打散，紫菜按包装说明清洗。','锅中加水煮开，放入紫菜。','缓缓倒入蛋液，待蛋花熟透，加盐和香油。'],['鸡蛋','芝麻']),
        ('胡萝卜鸡蛋炒饭','主食',15,'🍚',[('米饭',300,'g'),('胡萝卜',1,'根'),('鸡蛋',2,'个'),('食用油',15,'ml'),('盐',2,'g')],['胡萝卜切小丁，鸡蛋打散。','热油炒熟鸡蛋盛出，再炒熟胡萝卜丁。','加入妥善冷藏的熟米饭和鸡蛋，翻炒至充分热透，加盐。'],['鸡蛋']),
        ('西兰花炒虾仁','荤菜',20,'🥦',[('西兰花',250,'g'),('虾仁',200,'g'),('大蒜',2,'瓣'),('食用油',15,'ml'),('盐',2,'g')],['西兰花切小朵洗净，虾仁去虾线。','西兰花焯至断生，捞出沥水。','热油炒香蒜末，下虾仁炒熟，再加入西兰花和盐翻匀。'],['虾']),
        ('清炒手撕包菜','素菜',10,'🥬',[('包菜',300,'g'),('大蒜',3,'瓣'),('食用油',15,'ml'),('盐',2,'g')],['包菜洗净撕成小片，沥干水分。','热油炒香蒜片。','加入包菜大火翻炒至熟，加盐拌匀。'],[]),
    ]
    for i,(name,category,minutes,emoji,ings,steps,allergens) in enumerate(more):
        result.append(dict(id=f'new-{i+1}',name=name,category=category,taste='清香 · 家常',cook_time=minutes,image='/static/food/recipe-placeholder.svg',emoji=emoji,difficulty='简单',spicy_level='不辣',description='用几样日常食材，给餐桌添一道新味道。',allergens=allergens,servings=2,tags=['家常菜'],steps=steps,ingredients=[dict(name=n,quantity=q,unit=u,emoji='🥗') for n,q,u in ings]))
    return result


def register_discovery(app, ctx):
    user, family, db, uid = (ctx[x] for x in ('user','family','db','uid'))
    @app.get('/api/discovery/recipes')
    def recipes(u=Depends(user)):
        family(u)
        return catalog()

    @app.post('/api/discovery/recipes/{recipe_id}/import')
    def import_recipe(recipe_id: str, u=Depends(user)):
        f = family(u)
        template = next((d for d in catalog() if d['id']==recipe_id), None)
        if not template:
            raise HTTPException(404, '这道菜暂未收录')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            for row in c.execute("SELECT body FROM records WHERE kind='dishes'"):
                d = json.loads(row['body'])
                if d.get('family_id')==f['id'] and not d.get('archived') and (d.get('catalog_id')==recipe_id or d['name']==template['name']):
                    return {'dish':d, 'created':False}
            d = {**template, 'id':uid(), 'family_id':f['id'], 'catalog_id':recipe_id,
                 'description': template['description']+'\n\n做法：\n'+'\n'.join(f'{i+1}. {s}' for i,s in enumerate(template['steps']))}
            c.execute('INSERT INTO records VALUES(?,?,?)', ('dishes', d['id'], json.dumps(d,ensure_ascii=False)))
        return {'dish':d, 'created':True}
