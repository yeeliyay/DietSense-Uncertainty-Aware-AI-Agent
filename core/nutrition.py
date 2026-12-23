"""Gemini estimates meal energy without forcing catalog matching.
These estimates are explicitly uncertain, not measured nutrient facts.
"""
import json
import math
import os

SYSTEM = '''You help a Taiwan-based adult record foods from everyday Traditional-Chinese descriptions.
Extract foods actually mentioned. For each food, estimate a defensible approximate low/high kcal
range from a generic serving, explaining assumptions about ingredients, size, and preparation.
Do not pretend these values are retrieved from a nutrition database. Do not claim accurate values.
No food-name database match is required.
Estimate typical serving mass (estimated_grams), and approximate protein, carbs and fat in grams
(protein_g, carbs_g, fat_g) for each food even when exact label data is unavailable.
All quantities must be explicitly labeled estimated; do not confuse them with measured nutrients.
Estimate a plausible midpoint composition consistent within reason with calorie range.
Do not use zeros merely because nutrients are unknown. If estimation is impossible return null.
Do not fabricate precise-looking numbers: use rounded estimates.
Example: 飯糰 one typical serving could have estimated_grams 220, protein_g 12,
carbs_g 78, fat_g 14, with assumptions and a broad kcal range. If the user says 一個飯糰, estimate a generic Taiwanese
breakfast 飯糰 and mention 糯米、油條、肉鬆及配料 may change calories.
Preserve meal labels (早餐/午餐/晚餐/點心) and original serving phrases.
If the description could refer to radically different dishes, state uncertainty in notes.
Do not produce advice about weight loss or restrictions. No food? return foods=[].
Return a JSON object with top-level foods and notes, and each food with:
name, meal, serving, kcal_low, kcal_high, estimated_grams, protein_g, carbs_g, fat_g, assumptions (string), question (optional string).
Range is numeric kcal and positive. No unsupported precise nutritional breakdown.
Answer in Traditional Chinese. Avoid extra text outside JSON.'''

def validate_estimate(data):
    if not isinstance(data, dict) or not isinstance(data.get('foods'), list):
        raise ValueError('Gemini 回傳格式不正確，請重新嘗試。')
    foods=[]
    for row in data['foods'][:20]:
        if not isinstance(row,dict):
            raise ValueError('食品格式錯誤')
        name=str(row.get('name','')).strip()[:100]
        if not name: raise ValueError('缺少食品名稱')
        try:
            lo=float(row['kcal_low']); hi=float(row['kcal_high'])
        except (ValueError,TypeError,KeyError) as exc:
            raise ValueError('熱量範圍格式錯誤') from exc
        if not all(map(math.isfinite,[lo,hi])) or not 0 < lo <= hi <= 10000:
            raise ValueError('熱量範圍不合理，請重新解析')
        def optional_num(key, cap):
            value=row.get(key)
            if value is None or value=='': return None
            try: number=float(value)
            except (ValueError,TypeError) as exc: raise ValueError(f'{key} 格式錯誤') from exc
            if not math.isfinite(number) or not 0 <= number <= cap:
                raise ValueError(f'{key} 超出合理範圍')
            return round(number,1)
        grams_est=optional_num('estimated_grams',3000)
        protein_est=optional_num('protein_g',500)
        carbs_est=optional_num('carbs_g',1000)
        fat_est=optional_num('fat_g',500)
        foods.append({'name':name,'estimated_grams':grams_est,
            'protein_g':protein_est,'carbs_g':carbs_est,'fat_g':fat_est,
            'meal':str(row.get('meal') or '')[:30],
            'serving':str(row.get('serving') or '份量未明')[:100],
            'kcal_low':round(lo,1),'kcal_high':round(hi,1),
            'assumptions':str(row.get('assumptions') or '一般份量，實際可能不同')[:500],
            'question':str(row.get('question') or '')[:250]})
    return {'foods':foods,'notes':str(data.get('notes') or '')[:500]}
