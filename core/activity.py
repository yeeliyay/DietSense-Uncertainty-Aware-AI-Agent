"""Single Gemini call classifies mixed food/exercise entries and estimates energy.
The model estimates food and approximate MET; Python computes exercise energy
using the actual user weight. No food database matching is required.
"""
import json
import math
import os

SYSTEM = """You are DietSense, an input-interpretation agent for Traditional Chinese.
A single message may mention foods, exercises, both, or neither.
Classify each action into foods or exercises. Never classify exercise as food.
Examples:
- 今天早餐吃了一個飯糰 -> foods: 飯糰, exercises: []
- 胸推30公斤10下 -> foods: [], exercises: 胸推; load_kg=30, reps=10, sets=null, duration_minutes=null
- 早餐飯糰，晚上跑步30分鐘 -> both lists populated
- 臥推30公斤10下3組 -> load_kg=30, reps=10, sets=3
Do not invent weight-lifting sets, duration, exercise load or repetition count.
For food, estimate an illustrative kcal_low/kcal_high based on a typical Taiwanese portion,
with explicit assumptions; these are model estimates, NOT verified nutritional facts.
For exercise, distinguish stated facts (load_kg, reps, sets, duration_minutes) from guesses.
Suggest a plausible MET range (met_low/met_high) for exercise type, not a falsely exact MET.
If no training duration is supplied, estimate a rough active workout duration range
(duration_low_minutes / duration_high_minutes) from exercise type, reps and sets if possible.
For 10 reps of one chest-press set, approximate 0.5–2 minutes of active effort.
Do NOT invent rest periods or claim full workout/session duration; estimates based only on
reps exclude unknown rest periods and can significantly underestimate total session calories.
If sets were not given, leave sets null (may describe single observed set assumption).
If evidence is too weak for a useful duration estimate, return nulls and explain why.
If user supplies exact duration, still include plausible MET bounds; same applies to explicit
walking/running duration. No fabricated precision.
Do not give workout load (kg) as a food serving or confuse load_kg with body_weight_kg.
Return one JSON object, no prose:
{
  "foods": [{"name":"", "meal":"", "serving":"", "kcal_low":0, "kcal_high":0, "assumptions":"", "question":""}],
  "exercises": [{"name":"", "duration_minutes":null, "intensity":"", "load_kg":null, "reps":null, "sets":null, "met_low":3, "met_high":6, "duration_low_minutes":0.5, "duration_high_minutes":2, "assumptions":"", "question":""}],
  "notes":""
}
Skip unknown fields rather than inventing. Return [] for missing categories. Traditional Chinese output.
"""

def _num(row, key, low, high, integer=False):
    v=row.get(key)
    if v is None or v=='': return None
    try: f=float(v)
    except (ValueError,TypeError): raise ValueError(f'{key} 數值格式錯誤')
    if not math.isfinite(f) or not low<=f<=high: raise ValueError(f'{key} 超出合理範圍')
    if integer and not f.is_integer(): raise ValueError(f'{key} 必須為整數')
    return int(f) if integer else round(f,2)

def validate_activity_result(data):
    from .nutrition import validate_estimate
    if not isinstance(data,dict) or not isinstance(data.get('exercises'),list):
        raise ValueError('Gemini 回傳格式缺少 exercises')
    foods=validate_estimate({'foods':data.get('foods',[]),'notes':data.get('notes','')})['foods']
    exercises=[]
    for row in data['exercises'][:30]:
        if not isinstance(row,dict) or not str(row.get('name','')).strip():
            raise ValueError('運動名稱或格式錯誤')
        minutes=_num(row,'duration_minutes',0.1,600)
        load=_num(row,'load_kg',0,1000)
        reps=_num(row,'reps',1,1000,integer=True)
        sets=_num(row,'sets',1,100,integer=True)
        met=_num(row,'met',1,25)
        met_low=_num(row,'met_low',1,25)
        met_high=_num(row,'met_high',1,25)
        duration_low=_num(row,'duration_low_minutes',0.05,600)
        duration_high=_num(row,'duration_high_minutes',0.05,600)
        if (met_low is None or met_high is None) and met is not None:
            met_low=met_high=met
        if (met_low is not None and met_high is not None and met_low>met_high):
            raise ValueError('MET 區間顛倒')
        if (duration_low is not None and duration_high is not None and duration_low>duration_high):
            raise ValueError('運動時間區間顛倒')
        if minutes is not None:
            duration_low=duration_high=minutes
        elif duration_low is None or duration_high is None:
            # Fallback is only a rough estimate of active repetitions, excluding rest.
            # One known set can reasonably be 0.5-2 min; unknown sets treated as one recorded set.
            if reps is not None and reps>0:
                duration_low=round(max(.1,reps*(sets or 1)*.05),2)
                duration_high=round(min(600,reps*(sets or 1)*.2),2)
        if met_low is None or met_high is None:
            # Broad documented fallback for low-to-moderate resistance training.
            if any(n in str(row['name']) for n in ('胸推','臥推','重訓','深蹲','硬舉','肩推','划船','啞鈴','重量訓練')):
                met_low,met_high=3.,6.
        met=met if minutes is not None else None
        # Duration alone is not sufficient to calculate unless MET is present.
        exercises.append({'name':str(row['name']).strip()[:100],
            'duration_minutes':minutes,'load_kg':load,'reps':reps,'sets':sets,
            'met':met,'met_low':met_low,'met_high':met_high,
            'duration_low_minutes':duration_low,'duration_high_minutes':duration_high,
            'intensity':str(row.get('intensity') or '')[:100],
            'assumptions':str(row.get('assumptions') or '')[:500],
            'question':str(row.get('question') or '')[:250]})
    return {'foods':foods,'exercises':exercises,'notes':str(data.get('notes') or '')[:500]}

def estimate_exercise(exercise, body_weight_kg):
    """Gross MET energy is not reported; use net MET-1, avoiding base BMR overlap."""
    from .calculations import net_exercise_kcal
    minutes=exercise.get('duration_minutes'); met=exercise.get('met')
    if minutes is None or met is None:
        return None
    if not 20<=body_weight_kg<=350: raise ValueError('使用者體重不合理')
    return round(net_exercise_kcal(met,body_weight_kg,minutes),1)


def estimate_exercise_range(exercise, body_weight_kg):
    """Approximate *net active* kcal range; never equate active reps with full session duration.

    Returns None when even a rough duration/MET bound is unavailable.
    """
    from .calculations import net_exercise_kcal
    if not 20<=body_weight_kg<=350: raise ValueError('使用者體重不合理')
    lo_t=exercise.get('duration_low_minutes') or exercise.get('duration_minutes')
    hi_t=exercise.get('duration_high_minutes') or exercise.get('duration_minutes')
    lo_met=exercise.get('met_low') or exercise.get('met')
    hi_met=exercise.get('met_high') or exercise.get('met')
    if any(x is None for x in (lo_t,hi_t,lo_met,hi_met)): return None
    low=round(max(0,net_exercise_kcal(lo_met,body_weight_kg,lo_t)),1)
    high=round(max(0,net_exercise_kcal(hi_met,body_weight_kg,hi_t)),1)
    return low, max(low,high)
