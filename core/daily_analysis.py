"""Detailed, evidence-aware nutrition-style report; never diagnoses or invents missing meals."""
from collections import defaultdict
from datetime import timedelta


def build_detailed_report(day,profile,foods,exercises,ai_foods,ai_exercises,context,history,target,extra):
    consumed=sum(float(x.get('kcal') or 0) for x in foods)
    protein=sum(float(x.get('protein') or 0) for x in foods)
    carbs=sum(float(x.get('carbs') or 0) for x in foods)
    fat=sum(float(x.get('fat') or 0) for x in foods)
    weight=float(profile['weight_kg'])
    energy=protein*4+carbs*4+fat*9
    net=sum(float(x.get('net_kcal') or 0) for x in exercises)
    incomplete=bool(ai_foods) or not foods
    meals=defaultdict(lambda:{'kcal':0.,'names':[]})
    ai_by_id={x['id']:x for x in ai_foods}
    for food in foods:
        ai=ai_by_id.get(food['id'])
        meal=(ai or {}).get('meal') or '未標記餐次'
        meals[meal]['kcal']+=float(food['kcal'])
        meals[meal]['names'].append(food['food_name'])
    ai_low=sum(x['kcal_low'] for x in ai_foods)
    ai_high=sum(x['kcal_high'] for x in ai_foods)
    known=consumed-sum(x['kcal'] for x in ai_foods)
    total_low=known+ai_low;total_high=known+ai_high
    sources=defaultdict(int)
    for f in ai_foods:sources[f.get('source') or 'gemini_estimate']+=1
    pmin=round(weight*.8,1)
    pmoderate=round(weight*1.2,1)
    phigh=round(weight*1.6,1)
    macro_pct=[100*protein*4/energy if energy else 0,100*carbs*4/energy if energy else 0,100*fat*9/energy if energy else 0]
    target_total=target+extra
    recent=[x for x in history if (day-timedelta(days=6)).isoformat()<=x['log_date']<=day.isoformat()]
    lines=[f'# DietSense 詳細每日營養與運動分析 — {day.isoformat()}',
           '## 1. 紀錄完整性與數據可信度',
           f'- 今日已記錄 {len(foods)} 筆食品、{len(exercises)} 筆運動；**未記錄不代表沒有吃或沒有運動**。',
           f'- 來源：本機營養資料庫匹配 {sources["local_catalog"]} 筆；Gemini 獨立估算 {sources["gemini_estimate"]} 筆；其餘為手動或舊版資料。',
           f'- 當日包含 {len(ai_foods)} 筆有估算區間的食物。若餐次或份量尚未完整記錄，以下總量僅代表「已記錄部分」。',
           '- 本機資料庫的食品成分值是參考值；實際烹調、品牌、重量與配方可能造成差異。',
           '## 2. 熱量與每日目標',
           f'- 已記錄攝取：約 **{consumed:,.0f} kcal**。',
           f'- 其中 AI／資料庫匹配食品的估算區間加總：約 {total_low:,.0f}–{total_high:,.0f} kcal（其餘手動紀錄以輸入值計）。',
           f'- 基礎 TDEE 估算：約 **{target-goal_offset(profile["goal"]):,.0f} kcal／日**；目標攝取參考值 **{target_total:,.0f} kcal／日**（含已記錄額外運動）。',
           f'- 已記錄攝取與目標額度差：**{consumed-target_total:+,.0f} kcal**；這不是實際熱量盈餘或赤字的證據。',
           '- 目標值由估算公式推導，不是個人代謝量測；不建議只憑單日數據調整大量熱量。',
           '## 3. 三大營養素評估',
           f'- **蛋白質 {protein:.1f} g**（約 {macro_pct[0]:.1f}% 的巨量營養素熱量）；每公斤體重約 {protein/max(weight,.1):.2f} g/kg。',
           f'- **碳水化合物 {carbs:.1f} g**（約 {macro_pct[1]:.1f}%）。',
           f'- **脂肪 {fat:.1f} g**（約 {macro_pct[2]:.1f}%）。',
           f'- 4/4/9 公式推估的巨量營養素熱量約 {energy:.0f} kcal，與食品標示或 AI 熱量可能不同（纖維、四捨五入與估算誤差）。',
           '## 4. 蛋白質與肌肉恢復',
           f'- 一般成人蛋白質基礎參考量約 **{pmin:.0f} g／日**（0.8 g/kg）；有規律肌力訓練者常以 **{pmoderate:.0f}–{phigh:.0f} g／日**（1.2–1.6 g/kg）作為可討論的區間，非個人處方。',
           f'- 目前已記錄蛋白質 {protein:.1f} g；如尚有未記錄餐次，不應據此判定攝取不足。',
           '- 可考慮在已記錄餐次中安排雞蛋、豆製品、魚、肉或乳品等蛋白質來源；實際需求依健康狀態與運動目標調整。',
           '## 5. 餐次分布與份量',]
    if meals:
        for meal,record in meals.items():
            lines.append(f'- **{meal}**：{record["kcal"]:.0f} kcal；'+ '、'.join(record['names'][:15]))
        lines.append('- 若只有部分餐次有紀錄，不能推論其他餐次被省略，也不能用目前比例代表整日餐次分布。')
    else:lines.append('- 今日尚無餐次資料，無法分析分布。')
    lines += ['## 6. 蔬果、纖維、糖、鈉與飲水',
              '- 本次匯入的食品表主要包含熱量與三大營養素，**缺少完整的纖維、鈉、糖、蔬果份數與飲水量**；無法定量判定是否達標。',
              '- 可檢查已記錄餐點是否包含蔬菜、水果、全穀、豆類；若未記錄，不能視為沒有攝取。',
              '- 外食、含糖飲料與醬汁的實際糖、鈉及油量變異大，建議有標示時優先以包裝標示核對。',
              '## 7. 運動、消耗與恢復',
              f'- 已記錄額外運動淨消耗約 **{net:.0f} kcal**；這是估算，不是實際穿戴裝置測量。',
              '- 運動的 Gross（含靜息消耗）與 Net（扣除約 1 MET 靜息消耗）不同；此 App 以 Net 作為額外運動，避免和日常 TDEE 重複計入。']
    for e in exercises[:15]:
        lines.append(f'- {e["exercise_name"]}：紀錄 {e["minutes"]:g} 分鐘、MET {e["met"]:g}、額外約 {e["net_kcal"]:.0f} kcal。')
    unknown=[x for x in ai_exercises if x.get('kcal_low') is None]
    if unknown:
        lines.append(f'- 有 {len(unknown)} 筆運動因缺乏可靠時間／強度資料，不能精確估算整段運動熱量。')
    lines+=['## 8. 生活情境與個人化提醒']
    if context.get('busy'):lines.append('- 今天行程繁忙：可以優先選擇容易取得、含蛋白質及蔬菜的餐點，不必追求每餐完美。')
    if context.get('eating_out'):lines.append('- 今日有外食：請留意醬料、油量、份量與飲料甜度，這些是估算誤差主要來源。')
    if context.get('sleep_hours') is not None:lines.append(f'- 昨晚自填睡眠約 {context["sleep_hours"]:g} 小時；若有疲勞感，可留意休息與運動恢復。')
    if not any((context.get(k) for k in ('busy','eating_out','sleep_hours'))):lines.append('- 今日未提供額外情境；建議以完整紀錄為優先，不推測睡眠、壓力或健康狀況。')
    lines+=['## 9. 最近七天趨勢與可解讀範圍',
            f'- 最近七天有紀錄的天數：**{len(recent)} 天**；沒有紀錄的日期不納入零攝取或零運動。']
    if len(recent)>=3:
        avg=sum(x['consumed'] for x in recent)/len(recent)
        lines.append(f'- 有紀錄日期的平均「已記錄攝取」約 {avg:.0f} kcal／日；若漏記，平均值會偏低。')
    else:lines.append('- 目前不足三個有紀錄日，不適合判讀短期趨勢。')
    lines+=['## 10. 今日可執行的改善方向',
            '1. **先補齊紀錄：** 檢查餐次、飲料容量、油量及實際重量，提升分析可信度。',
            '2. **優先改善食物組合：** 每餐視情況搭配蛋白質、蔬菜及適量主食，不單看熱量。',
            '3. **運動記錄更完整：** 若是重訓，補充整段訓練時間與休息時間；只有負重／次數無法代表整場消耗。',
            '4. **用多日趨勢判斷：** 不因單日估算高低而過度限制飲食或補償性運動。',
            '\n---\n**資料限制：** 本報告為 DietSense 資料輔助的營養教育與自我追蹤，不是營養師診斷、個人醫療處方；若有特殊疾病、孕期、飲食障礙風險或需特殊飲食，應向合格專業人員諮詢。']
    return '\n'.join(lines)


def goal_offset(goal):
    from .calculations import goal_adjustment
    return goal_adjustment(goal)


def gemini_dietitian_style_report(base_report,model=None):
    from .gemini_client import response_text
    system='''你是 DietSense 的營養教育報告撰寫助理，使用繁體中文，以註冊營養師常用的專業評估結構與細緻程度撰寫，但不得自稱具執照的營養師或提供醫療診斷。
請根據提供的已記錄事實，寫出完整詳細、易懂、具體的每日飲食與運動評估（至少涵蓋10個主題：資料完整性、總熱量、蛋白質、碳水、脂肪、餐次、蔬果/纖維/糖/鈉的資料限制、運動、生活情境、今日可執行的改善策略）。
必須區分資料庫來源與 AI 估算、解釋不確定性；絕不可創造不存在的食品、份量、營養素、活動或病史。未記錄餐次不等於沒有吃，不能斷言實際熱量赤字或營養不足。保留所有原始數值與單位，不可擅自更改。避免羞辱、過度限制熱量或鼓勵補償性運動。若資料不足，明確說無法判定。以有條理的 Markdown 章節回覆。'''
    return response_text(system,base_report,model)
