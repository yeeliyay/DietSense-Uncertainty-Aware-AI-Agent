import sqlite3
import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DB=ROOT/'data'/'health.db'

def connect():
    con=sqlite3.connect(DB)
    con.row_factory=sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con

def init():
    DB.parent.mkdir(exist_ok=True)
    with connect() as c:
        c.executescript((ROOT/'schema.sql').read_text(encoding='utf-8'))
        if c.execute('SELECT COUNT(*) FROM foods').fetchone()[0]==0:
            with (ROOT/'data'/'seed_foods.csv').open(encoding='utf-8-sig',newline='') as f:
                for row in csv.DictReader(f):
                    c.execute('INSERT INTO foods(name,kcal_100g,protein_100g,carbs_100g,fat_100g,category) VALUES (?,?,?,?,?,?)',
                              (row['name'],row['kcal_100g'],row['protein_100g'],row['carbs_100g'],row['fat_100g'],row['category']))

def all_foods():
    with connect() as c: return [dict(x) for x in c.execute('SELECT * FROM foods ORDER BY name')]

def get_user():
    with connect() as c:
        r=c.execute('SELECT * FROM users WHERE id=1').fetchone()
        return dict(r) if r else None

def save_user(name,age,sex,height,weight,activity,goal):
    with connect() as c:
        c.execute("""INSERT INTO users(id,name,age,sex,height_cm,weight_kg,activity_factor,goal)
             VALUES (1,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
             name=excluded.name, age=excluded.age, sex=excluded.sex,
             height_cm=excluded.height_cm, weight_kg=excluded.weight_kg,
             activity_factor=excluded.activity_factor, goal=excluded.goal,updated_at=CURRENT_TIMESTAMP""",
             (name,age,sex,height,weight,activity,goal))

def add_food(food, date, grams):
    ratio=grams/100
    with connect() as c:
        c.execute("""INSERT INTO food_logs(user_id,food_id,log_date,grams,food_name,kcal,protein,carbs,fat,category)
         VALUES(1,?,?,?,?,?,?,?,?,?)""",
         (food['id'],date,grams,food['name'],food['kcal_100g']*ratio,
          food['protein_100g']*ratio,food['carbs_100g']*ratio,food['fat_100g']*ratio,food['category']))

def add_catalog_food(food, date, grams):
    """Manual offline entry; only for explicit per-100g records."""
    if food.get('unit')!='100g':
        raise ValueError('僅可直接使用每100克資料；100ml或單位不明請改用Gemini解析')
    if not 0<float(grams)<=3000:raise ValueError('重量需在1–3000g')
    ratio=float(grams)/100
    with connect() as c:
        cur=c.execute("INSERT INTO food_logs(user_id,food_id,log_date,grams,food_name,kcal,protein,carbs,fat,category) VALUES(1,NULL,?,?,?,?,?,?,?,'本機資料庫')",
            (date,float(grams),food['name'],food['kcal']*ratio,food['protein']*ratio,food['carbs']*ratio,food['fat']*ratio))
        c.execute('INSERT INTO food_catalog_matches(food_log_id,catalog_id,source,catalog_name,unit) VALUES(?,?,?,?,?)',
                  (cur.lastrowid,food['id'],food['source'],food['name'],food['unit']))
    return cur.lastrowid

def add_exercise(date,name,minutes,met,kcal):
    with connect() as c:
        c.execute('INSERT INTO exercise_logs(user_id,log_date,exercise_name,minutes,met,net_kcal) VALUES(1,?,?,?,?,?)',(date,name,minutes,met,kcal))

def logs(table,date):
    if table not in ('food_logs','exercise_logs'): raise ValueError('Invalid table')
    with connect() as c: return [dict(x) for x in c.execute(f'SELECT * FROM {table} WHERE user_id=1 AND log_date=? ORDER BY id DESC',(date,))]

def delete_log(table,log_id):
    if table not in ('food_logs','exercise_logs'): raise ValueError('Invalid table')
    with connect() as c: c.execute(f'DELETE FROM {table} WHERE id=? AND user_id=1',(log_id,))

def history():
    with connect() as c:
        return [dict(r) for r in c.execute("""SELECT d.log_date,
          COALESCE((SELECT SUM(kcal) FROM food_logs f WHERE f.user_id=1 AND f.log_date=d.log_date),0) AS consumed,
          COALESCE((SELECT SUM(net_kcal) FROM exercise_logs e WHERE e.user_id=1 AND e.log_date=d.log_date),0) AS exercise
          FROM (SELECT log_date FROM food_logs WHERE user_id=1 UNION SELECT log_date FROM exercise_logs WHERE user_id=1) d
          ORDER BY d.log_date""")]

def get_context(date):
    with connect() as c:
        row=c.execute('SELECT * FROM day_context WHERE user_id=1 AND log_date=?',(date,)).fetchone()
        return dict(row) if row else {}

def save_context(date,busy,eating_out,sleep_hours,note):
    with connect() as c:
        c.execute('''INSERT INTO day_context(user_id,log_date,busy,eating_out,sleep_hours,note)
                     VALUES(1,?,?,?,?,?) ON CONFLICT(user_id,log_date) DO UPDATE SET
                     busy=excluded.busy,eating_out=excluded.eating_out,
                     sleep_hours=excluded.sleep_hours,note=excluded.note,updated_at=CURRENT_TIMESTAMP''',
                  (date,int(busy),int(eating_out),sleep_hours,note[:500]))

def get_preferences():
    with connect() as c:
        r=c.execute('SELECT * FROM agent_preferences WHERE user_id=1').fetchone()
        return dict(r) if r else {'proactive_enabled':0,'preferred_reminder_hour':20}

def save_preferences(enabled,hour):
    with connect() as c:
        c.execute('''INSERT INTO agent_preferences(user_id,proactive_enabled,preferred_reminder_hour)
                     VALUES(1,?,?) ON CONFLICT(user_id) DO UPDATE SET
                     proactive_enabled=excluded.proactive_enabled,
                     preferred_reminder_hour=excluded.preferred_reminder_hour''',(int(enabled),int(hour)))

def save_feedback(day,reason,response):
    with connect() as c:
        c.execute('INSERT INTO agent_feedback(user_id,log_date,reason,response) VALUES(1,?,?,?)',
                  (day,reason[:200],response[:300]))

def add_estimated_food(date, food):
    """Store selected AI estimate with explicit range; no catalog matching."""
    from .nutrition import validate_estimate
    item=validate_estimate({'foods':[food]})['foods'][0]
    midpoint=(item['kcal_low']+item['kcal_high'])/2
    with connect() as c:
        cursor=c.execute('''INSERT INTO food_logs
          (user_id,food_id,log_date,grams,food_name,kcal,protein,carbs,fat,category)
          VALUES(1,NULL,?,0,?, ?,0,0,0,'AI估算')''',
          (date,item['name'],midpoint))
        c.execute('''UPDATE food_logs SET protein=?,carbs=?,fat=? WHERE id=?''',
                (item.get('protein_g') or 0,item.get('carbs_g') or 0,item.get('fat_g') or 0,cursor.lastrowid))
        c.execute('''INSERT INTO food_ai_nutrients(food_log_id,estimated_grams,protein_g,carbs_g,fat_g) VALUES(?,?,?,?,?)''',
                 (cursor.lastrowid,item.get('estimated_grams'),item.get('protein_g'),item.get('carbs_g'),item.get('fat_g')))
        c.execute('''INSERT INTO food_ai_estimates
          (food_log_id,kcal_low,kcal_high,serving,meal,assumptions)
          VALUES(?,?,?,?,?,?)''',
          (cursor.lastrowid,item['kcal_low'],item['kcal_high'],item['serving'],item['meal'],item['assumptions']))
    return cursor.lastrowid

def estimated_food_details(date):
    with connect() as c:
        return [dict(x) for x in c.execute('''SELECT f.id, f.food_name, f.kcal,
            e.kcal_low, e.kcal_high, e.serving, e.meal, e.assumptions, e.source,
            m.source AS catalog_source,m.catalog_name AS catalog_name,m.unit AS catalog_unit,
            n.estimated_grams,n.protein_g,n.carbs_g,n.fat_g
            FROM food_logs f JOIN food_ai_estimates e ON e.food_log_id=f.id
            LEFT JOIN food_ai_nutrients n ON n.food_log_id=f.id
            LEFT JOIN food_catalog_matches m ON m.food_log_id=f.id
            WHERE f.user_id=1 AND f.log_date=? ORDER BY f.id DESC''',(date,))]


def save_mixed_estimates(date, foods, exercises, body_weight_kg, references=None,
                         catalog_references=None,exercise_references=None):
    # Atomic save. Missing duration means unestimated, not measured zero.
    from .nutrition import validate_estimate
    from .activity import validate_activity_result, estimate_exercise_range
    normalized=validate_activity_result({'foods':foods,'exercises':exercises})
    foods=normalized['foods']; exercises=normalized['exercises']
    if not foods and not exercises: raise ValueError('沒有可儲存的飲食或運動')
    food_ids=[]; exercise_ids=[]
    references=references or []
    catalog_references=catalog_references or []
    exercise_references=exercise_references or []
    with connect() as c:
        for f in foods:
            midpoint=(f['kcal_low']+f['kcal_high'])/2
            cur=c.execute('''INSERT INTO food_logs
                (user_id,food_id,log_date,grams,food_name,kcal,protein,carbs,fat,category)
                VALUES(1,NULL,?,0,?, ?,0,0,0,'AI估算')''',(date,f['name'],midpoint))
            c.execute('''INSERT INTO food_ai_estimates
                (food_log_id,kcal_low,kcal_high,serving,meal,assumptions,source)
                VALUES(?,?,?,?,?,?,?)''',(cur.lastrowid,f['kcal_low'],f['kcal_high'],f['serving'],f['meal'],f['assumptions'],
                  'local_catalog' if len(food_ids)<len(catalog_references) and catalog_references[len(food_ids)] else 'gemini_estimate'))
            c.execute('''INSERT INTO food_ai_nutrients(food_log_id,estimated_grams,protein_g,carbs_g,fat_g)
                VALUES(?,?,?,?,?)''',(cur.lastrowid,f.get('estimated_grams'),f.get('protein_g'),
                    f.get('carbs_g'),f.get('fat_g')))
            c.execute('''UPDATE food_logs SET protein=?,carbs=?,fat=? WHERE id=?''',
                      (f.get('protein_g') or 0,f.get('carbs_g') or 0,f.get('fat_g') or 0,cur.lastrowid))
            # Persist only FatSecret identifiers, never its response payload or nutrition data.
            idx=len(food_ids)
            if idx<len(references) and references[idx] and references[idx].get('food_id'):
                ref=references[idx]
                c.execute('INSERT INTO food_reference_ids(food_log_id,fatsecret_food_id,fatsecret_serving_id) VALUES(?,?,?)',
                    (cur.lastrowid,str(ref['food_id']),str(ref.get('serving_id') or '') or None))
            if idx<len(catalog_references) and catalog_references[idx]:
                r=catalog_references[idx]
                c.execute('''INSERT INTO food_catalog_matches(food_log_id,catalog_id,source,catalog_name,unit) VALUES(?,?,?,?,?)''',
                          (cur.lastrowid,r['catalog_id'],r['source'],r['name'],r['unit']))
            food_ids.append(cur.lastrowid)
        for e in exercises:
            energy=estimate_exercise_range(e,body_weight_kg)
            kcal=round(sum(energy)/2,1) if energy is not None else None
            # Document estimability independently from total; no fake number for reps alone.
            minutes=e['duration_minutes'] or (
                (e['duration_low_minutes']+e['duration_high_minutes'])/2
                if energy is not None else 0)
            met=e['met'] or (
                (e['met_low']+e['met_high'])/2 if energy is not None else 1)
            cur=c.execute('''INSERT INTO exercise_logs
                (user_id,log_date,exercise_name,minutes,met,net_kcal)
                VALUES(1,?,?,?,?,?)''',(date,e['name'],minutes,met,kcal if kcal is not None else 0))
            c.execute('''INSERT INTO exercise_ai_details
                (exercise_log_id,load_kg,reps,sets,kcal_low,kcal_high,assumptions,intensity,source)
                VALUES(?,?,?,?,?,?,?,?,'gemini_estimate')''',(cur.lastrowid,e['load_kg'],e['reps'],e['sets'],
                  None if energy is None else energy[0],
                  None if energy is None else energy[1],e['assumptions'],e['intensity']))
            c.execute('''INSERT INTO exercise_ai_ranges
                (exercise_log_id,duration_low_minutes,duration_high_minutes,met_low,met_high)
                VALUES(?,?,?,?,?)''',(cur.lastrowid,e.get('duration_low_minutes'),e.get('duration_high_minutes'),
                     e.get('met_low'),e.get('met_high')))
            idx=len(exercise_ids)
            if idx<len(exercise_references) and exercise_references[idx]:
                r=exercise_references[idx]
                c.execute('''INSERT INTO exercise_catalog_matches(exercise_log_id,catalog_id,source,met) VALUES(?,?,?,?)''',
                          (cur.lastrowid,r['catalog_id'],r['source'],r['met']))
            exercise_ids.append(cur.lastrowid)
    return {'food_ids':food_ids,'exercise_ids':exercise_ids}


def exercise_ai_details(date):
    with connect() as c:
        return [dict(r) for r in c.execute('''SELECT x.*,e.exercise_name,e.minutes,e.met,e.net_kcal,
            r.duration_low_minutes,r.duration_high_minutes,r.met_low,r.met_high
          FROM exercise_ai_details x JOIN exercise_logs e ON x.exercise_log_id=e.id
          LEFT JOIN exercise_ai_ranges r ON r.exercise_log_id=e.id
          WHERE e.user_id=1 AND e.log_date=? ORDER BY e.id DESC''',(date,))]
