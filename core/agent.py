"""AI-assisted input parsing: interpretation never writes records or invents nutrient facts."""
import json
import os
import re
from difflib import get_close_matches

ACTIVITIES = {'步行': 3.5, '走路': 3.5, '慢跑': 8.0, '跑步': 8.0,
              '騎自行車': 6.8, '騎車': 6.8, '重量訓練': 3.5, '重訓': 3.5,
              '瑜伽': 2.5}
ALIASES = {'飯': '白飯', '米飯': '白飯', '雞胸肉': '雞胸肉（熟）',
           '蛋': '水煮蛋', '雞蛋': '水煮蛋', '牛奶': '全脂鮮奶',
           '花椰菜': '花椰菜', '豆腐': '豆腐'}

PROMPT = """You are a Traditional-Chinese food/exercise text parser.
Extract only explicitly mentioned records. NEVER invent food weights or nutrition.
If quantity is given as bowls, pieces, cups, etc, preserve original unit, set grams null.
If precise grams are stated, fill grams. Separate food from exercise. For exercise,
extract duration_minutes; if absent set null. Never estimate calories.
Return ONLY a JSON object with keys foods, exercises, questions.
Each food object: name, grams (number or null), quantity (number or null), unit (str), meal (str), uncertain (bool).
Each exercise object: name, duration_minutes (number or null), intensity (str), uncertain (bool).
Questions is a list of short clarification questions. This is not medical advice.
"""

def _validate(obj):
    if not isinstance(obj, dict):
        raise ValueError('Parser did not return JSON object')
    foods, exercises = [], []
    for f in obj.get('foods', [])[:20]:
        if not isinstance(f, dict) or not str(f.get('name', '')).strip():
            continue
        grams = f.get('grams')
        grams = float(grams) if grams is not None and str(grams).strip() else None
        if grams is not None and not 0 < grams <= 3000:
            raise ValueError('Food grams out of range')
        foods.append({'name': str(f['name'])[:100], 'grams': grams,
                      'quantity': f.get('quantity'), 'unit': str(f.get('unit') or '')[:30],
                      'meal': str(f.get('meal') or '')[:40], 'uncertain': bool(f.get('uncertain', False))})
    for e in obj.get('exercises', [])[:20]:
        if not isinstance(e, dict) or not str(e.get('name', '')).strip():
            continue
        minutes = e.get('duration_minutes')
        minutes = float(minutes) if minutes is not None and str(minutes).strip() else None
        if minutes is not None and not 0 < minutes <= 600:
            raise ValueError('Exercise duration out of range')
        exercises.append({'name': str(e['name'])[:100], 'duration_minutes': minutes,
                          'intensity': str(e.get('intensity') or '')[:50],
                          'uncertain': bool(e.get('uncertain', False))})
    return {'foods': foods, 'exercises': exercises,
            'questions': [str(q)[:200] for q in obj.get('questions', [])[:10]]}

def offline_parse(query):
    """Conservative fallback; parses only known items with explicit gram/minute units."""
    foods, exercises = [], []
    known_foods = ['雞胸肉', '水煮蛋', '全脂鮮奶', '花椰菜', '白飯', '地瓜', '香蕉', '鮭魚', '豆腐', '蘋果', '牛奶']
    for name in known_foods:
        if name not in query:
            continue
        # Accept only grams directly following known food name; no inferred amounts.
        m = re.search(re.escape(name) + r'\s*(\d+(?:\.\d+)?)\s*(?:克|g\b)', query)
        if m:
            foods.append({'name': name, 'grams': float(m.group(1)),
                          'quantity': None, 'unit': 'g', 'meal': '', 'uncertain': False})
    for name in sorted(ACTIVITIES, key=len, reverse=True):
        if name not in query:
            continue
        m = re.search(re.escape(name) + r'\s*(\d+)\s*(分鐘|分|小時)', query)
        if m:
            minutes = float(m.group(1)) * (60 if m.group(2) == '小時' else 1)
            if 0 < minutes <= 600:
                exercises.append({'name': name, 'duration_minutes': minutes,
                                  'intensity': '', 'uncertain': True})
                break
    return _validate({'foods': foods, 'exercises': exercises,
                      'questions': [] if foods or exercises else ['離線模式只支援已知食品的明確克數，或運動名稱與時間；請補充份量，或啟用 Gemini。']})

def parse(query, provider='offline', model=None):
    if not query or len(query) > 4000:
        raise ValueError('請輸入 1～4000 字文字')
    if provider == 'offline':
        return offline_parse(query)
    if provider == 'gemini':
        from .gemini_client import response_json
        result=response_json(PROMPT,query,model)
        return _validate(result)
    raise ValueError('Unknown provider')

def match_food(name, food_rows):
    lookup = {f['name']: f for f in food_rows}
    name = ALIASES.get(name.strip(), name.strip())
    if name in lookup:
        return lookup[name], 'exact'
    matches = get_close_matches(name, list(lookup), n=1, cutoff=0.85)
    return (lookup[matches[0]], 'possible') if matches else (None, 'not_found')

def match_activity(name):
    name = name.strip()
    if name in ACTIVITIES:
        return name, ACTIVITIES[name]
    matches = get_close_matches(name, list(ACTIVITIES), n=1, cutoff=0.83)
    return (matches[0], ACTIVITIES[matches[0]]) if matches else (None, None)

def polish_report(base_report, provider='offline', model=None):
    """Optional LLM narrative: never change numeric facts in base_report."""
    if provider == 'offline':
        return base_report
    request = ('Rewrite the following Taiwanese Traditional-Chinese daily nutrition report in clear, '
               'supportive, non-judgmental Chinese. Preserve every number exactly. '
               'Never assume missing records mean zero intake, avoid diagnosis and punitive dieting. '
               'Use existing observations only; do not invent food, exercise or medical data.\n\n' + base_report)
    if provider == 'gemini':
        from .gemini_client import response_text
        return response_text('You polish a nutrition report without changing any numbers or inventing facts.',request,model)
    raise ValueError('Unknown provider')
