def advise(kcal, target, protein, weight, food_count, vegetable_count):
    tips=[]
    if food_count==0:
        return ["尚未建立今日飲食紀錄；請先記錄食物，避免將不完整的資料當成整日攝取。"]
    if kcal>target+200:
        tips.append("目前紀錄攝取高於估計目標；可檢查飲料、零食和份量，並參考一週平均，不必跳餐補償。")
    if protein<0.8*weight:
        tips.append("目前紀錄的蛋白質較少；若今日尚有餐次，可搭配豆腐、豆類、蛋、魚或肉。")
    if vegetable_count==0:
        tips.append("目前尚未記錄蔬菜；可在正餐加入多種類蔬菜。")
    if not tips:
        tips.append("目前記錄沒有觸發基本警示；仍應兼顧水果、全穀、蔬菜及長期飲食多樣性。")
    tips.append("以上僅根據已輸入資料提供參考，不能代替營養師或醫療建議。")
    return tips
