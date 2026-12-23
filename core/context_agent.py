"""Non-clinical context-aware suggestions and opt-in proactive inbox."""
from datetime import date, timedelta
from collections import Counter


def analyze_context(day, profile, foods, exercise, history, context, daily_target=None):
    messages = []
    context = context or {}
    count = len(foods)
    if not count:
        messages.append({'priority': 'information', 'reason': '尚無當日飲食紀錄',
                         'suggestion': '若你今天已經用餐，可補記食物；未記錄不代表沒有攝取。'})
    categories = {r['category'] for r in foods}
    if count and '蔬菜' not in categories:
        messages.append({'priority': 'low', 'reason': '尚未記錄蔬菜',
                         'suggestion': '下一餐若方便，可以加入一份蔬菜；也可能只是尚未記錄。'})
    if context.get('eating_out'):
        messages.append({'priority': 'information', 'reason': '今日有外食情境',
                         'suggestion': '外食份量與烹調油容易有估算誤差，建議檢查主食、醬汁與飲料份量。'})
    if context.get('busy'):
        messages.append({'priority': 'low', 'reason': '今日行程較忙',
                         'suggestion': '優先選擇容易取得的均衡餐點，不必為追蹤而省略用餐。'})
    if context.get('sleep_hours') is not None and context['sleep_hours'] < 6:
        messages.append({'priority': 'information', 'reason': '今日睡眠時間較短（自行填寫）',
                         'suggestion': '可觀察疲勞與食慾是否受影響；不根據睡眠時數直接推定熱量需求。'})
    recent = [r for r in history if (day-timedelta(days=6)).isoformat() <= r['log_date'] <= day.isoformat()]
    active_days = sum(1 for r in recent if r['exercise'] > 0)
    if len(recent) >= 3 and active_days == 0:
        messages.append({'priority': 'low', 'reason': '最近紀錄中尚無額外運動',
                         'suggestion': '若身體狀況允許，可從日常散步開始；也請確認是否只是未記錄活動。'})
    # Do not treat zeros/missing days as actual calorie deficits.
    return messages

def daily_report(day, foods, exercise, history, context, suggestions):
    intake = sum(f['kcal'] for f in foods)
    net_activity = sum(e['net_kcal'] for e in exercise)
    recent = [r for r in history if (day-timedelta(days=6)).isoformat() <= r['log_date'] <= day.isoformat()]
    completed = len(recent)
    lines = [f'# DietSense 每日分析 — {day.isoformat()}',
             f'- 已記錄食物：{len(foods)} 筆，合計約 {intake:.0f} kcal',
             f'- 已記錄運動：{len(exercise)} 筆，額外淨消耗估計約 {net_activity:.0f} kcal',
             f'- 最近 7 天有紀錄的天數：{completed} 天（未記錄不視為 0 kcal）',
             '- 以上均為估計值；不完整的飲食紀錄不能推定真實熱量赤字。',
             '\n## 情境感知建議']
    lines += [f'- **{m["reason"]}：** {m["suggestion"]}' for m in suggestions] or ['- 尚無需要特別提示的事項。']
    return '\n'.join(lines)
