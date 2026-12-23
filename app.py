import datetime as dt
import pandas as pd
import streamlit as st
from core import database as db
from core.calculations import bmr,tdee,net_exercise_kcal,goal_adjustment
from core.recommendations import advise
from core.agent import polish_report
from core.activity import estimate_exercise_range, validate_activity_result
from core.auto_log import auto_save_entry, parse_with_gemini
from core.context_agent import analyze_context, daily_report
from core.daily_analysis import build_detailed_report, gemini_dietitian_style_report
from core.catalog import search_food,search_exercise,statistics,catalog_available
from core.gemini_client import DEFAULT_MODEL
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

st.set_page_config(page_title='DietSense: Related Work on Uncertainty-Aware Domain AI Agents for Dietary and Exercise Management',page_icon='🥗',layout='wide')
db.init()
st.title('DietSense: Related Work on Uncertainty-Aware  \nDomain AI Agents for Dietary and Exercise  \nManagement')
st.caption('Python + Streamlit + SQLite + 本機營養資料（選用） + Gemini + FatSecret（選用）｜營養估算非實測或醫療建議')
profile=db.get_user()
with st.sidebar:
    st.header('👤 個人資料')
    with st.form('profile'):
        name=st.text_input('暱稱',value=profile['name'] if profile else '使用者')
        age=st.number_input('年齡',min_value=18,max_value=120,value=profile['age'] if profile else 23)
        sex=st.selectbox('計算公式參數', ['male','female'],index=0 if not profile or profile['sex']=='male' else 1,format_func=lambda x:'男性公式' if x=='male' else '女性公式')
        height=st.number_input('身高（cm）',min_value=100.,max_value=250.,value=float(profile['height_cm']) if profile else 170.)
        weight=st.number_input('體重（kg）',min_value=20.,max_value=350.,value=float(profile['weight_kg']) if profile else 70.)
        factors={'久坐（不含另記運動）':1.2,'輕度日常活動':1.375,'中度日常活動':1.55,'高度日常活動':1.725}
        labels=list(factors)
        current_factor=profile['activity_factor'] if profile else 1.2
        activity=st.selectbox('日常活動程度（請排除額外記錄的運動）',labels,index=min(range(len(labels)),key=lambda i:abs(factors[labels[i]]-current_factor)))
        goals=['維持體重','溫和減脂','溫和增重']
        goal=st.selectbox('目標',goals,index=goals.index(profile['goal']) if profile and profile['goal'] in goals else 0)
        if st.form_submit_button('儲存個人設定',use_container_width=True):
            db.save_user(name,age,sex,height,weight,factors[activity],goal)
            st.rerun()
if not profile:
    st.info('請先在左側儲存個人資料，開始建立每日紀錄。')
    st.stop()
base=bmr(profile['weight_kg'],profile['height_cm'],profile['age'],profile['sex'])
daily=tdee(profile['weight_kg'],profile['height_cm'],profile['age'],profile['sex'],profile['activity_factor'])
target=daily+goal_adjustment(profile['goal'])
date=st.date_input('紀錄日期',value=dt.date.today())
date_str=date.isoformat()
food_logs=db.logs('food_logs',date_str)
exercise_logs=db.logs('exercise_logs',date_str)
consumed=sum(x['kcal'] for x in food_logs)
protein=sum(x['protein'] for x in food_logs)
carbs=sum(x['carbs'] for x in food_logs)
fat=sum(x['fat'] for x in food_logs)
extra=sum(x['net_kcal'] for x in exercise_logs)
expected=daily+extra
remaining=target+extra-consumed
c1,c2,c3,c4=st.columns(4)
c1.metric('基礎代謝 BMR',f'{base:,.0f} kcal')
c2.metric('日常 TDEE（估計）',f'{daily:,.0f} kcal')
c3.metric('已記錄攝取',f'{consumed:,.0f} kcal')
c4.metric('額外運動淨消耗',f'{extra:,.0f} kcal')
st.caption(f'估計總消耗 {expected:,.0f} kcal｜目標攝取額度（包含額外運動）{target+extra:,.0f} kcal｜目標額度差 {remaining:+,.0f} kcal。未記錄完整餐次時，不能將差額解讀成實際熱量赤字。')
st.progress(min(1.,consumed/max(1,target+extra)),text=f'攝取目標進度：{consumed:,.0f} / {target+extra:,.0f} kcal')
tab1,tab2,tab3,tab4,tab5,tab6=st.tabs(['🍽️ 飲食紀錄','🏃 運動紀錄','📊 每日分析','📅 歷史統計','💬 Gemini 一鍵記錄','🧠 智慧情境與報告'])
with tab1:
    foods=db.all_foods()
    with st.form('add_food'):
        chosen=st.selectbox('食物',foods,format_func=lambda x:f"{x['name']}（{x['kcal_100g']:.0f} kcal / 100g）")
        grams=st.number_input('攝取重量（g）',min_value=1.,max_value=3000.,value=100.,step=10.)
        if st.form_submit_button('新增飲食紀錄'):
            db.add_food(chosen,date_str,grams)
            st.rerun()
    st.markdown('#### 🔎 本機食品資料庫（手動搜尋，非必要）')
    query=st.text_input('搜尋中文食物、俗名或品牌（自動記錄仍請使用 Gemini 分頁）',key='catalog_food_query')
    matches=[r for r in search_food(query,limit=10) if r['unit']=='100g'] if query.strip() else []
    if matches:
        with st.form('catalog_manual_food'):
            picked=st.selectbox('搜尋結果',matches,format_func=lambda x:f"{x['name']}｜{x['source']}｜{x['kcal']:g} kcal/100g")
            grams2=st.number_input('實際食用重量（g）',min_value=1.,max_value=3000.,value=100.,step=10.,key='manual_catalog_grams')
            if st.form_submit_button('使用本機資料新增紀錄'):
                db.add_catalog_food(picked,date_str,grams2)
                st.rerun()
    elif query.strip():st.info('未找到可直接以每100克換算的可靠候選。可使用 Gemini 自動解析。')
    if food_logs:
        ai_food={x['id']:x for x in db.estimated_food_details(date_str)}
        def fmt_est(value, unit=''):
            return f'約 {value:g}{unit}（AI估算）' if value is not None else '無法估算'
        st.dataframe(pd.DataFrame([{'ID':r['id'],'食物':r['food_name'],
            '重量(g)':fmt_est(ai_food.get(r['id'],{}).get('estimated_grams')) if r['category']=='AI估算' else r['grams'],
            '熱量(kcal)':f"約 {r['kcal']:.0f}（{ai_food[r['id']]['kcal_low']:.0f}–{ai_food[r['id']]['kcal_high']:.0f}）" if r['id'] in ai_food else round(r['kcal'],1),
            '蛋白質(g)':fmt_est(ai_food.get(r['id'],{}).get('protein_g')) if r['category']=='AI估算' else round(r['protein'],1),
            '碳水(g)':fmt_est(ai_food.get(r['id'],{}).get('carbs_g')) if r['category']=='AI估算' else round(r['carbs'],1),
            '脂肪(g)':fmt_est(ai_food.get(r['id'],{}).get('fat_g')) if r['category']=='AI估算' else round(r['fat'],1),
            '資料來源':ai_food[r['id']]['source'] if r['id'] in ai_food else r['category']} for r in food_logs]),hide_index=True,use_container_width=True)
        remove=st.selectbox('刪除飲食紀錄 ID',[r['id'] for r in food_logs],key='food_remove')
        if st.button('刪除選取飲食紀錄'):
            db.delete_log('food_logs',remove)
            st.rerun()
    else: st.info('當日沒有飲食紀錄。')
    st.caption('內建食物資料僅供程式示範，商品品牌、製法與份量不同會影響營養值。')
with tab2:
    activities={'步行（一般）':3.5,'慢跑':8.0,'中等強度騎自行車':6.8,'一般重量訓練':3.5,'瑜伽':2.5}
    with st.form('add_exercise'):
        chosen_sport=st.selectbox('運動類型',list(activities))
        minutes=st.number_input('運動時間（分鐘）',min_value=1,max_value=600,value=30)
        if st.form_submit_button('新增運動紀錄'):
            met=activities[chosen_sport]
            db.add_exercise(date_str,chosen_sport,minutes,met,net_exercise_kcal(met,profile['weight_kg'],minutes))
            st.rerun()
    st.markdown('#### 🔎 本機運動消耗對照表（手動搜尋）')
    ex_query=st.text_input('搜尋運動項目',key='catalog_exercise_query')
    ex_matches=search_exercise(ex_query,limit=8) if ex_query.strip() else []
    if ex_matches:
        with st.form('catalog_manual_exercise'):
            picked=st.selectbox('對照表運動',ex_matches,format_func=lambda x:f"{x['name']}｜MET約{x['met']:.2f}｜{x['source']}")
            mins=st.number_input('實際運動時間（分鐘）',min_value=1,max_value=600,value=30,key='manual_exercise_mins')
            if st.form_submit_button('使用本機運動對照表新增紀錄'):
                db.add_exercise(date_str,picked['name'],mins,picked['met'],net_exercise_kcal(picked['met'],profile['weight_kg'],mins))
                st.rerun()
    elif ex_query.strip():st.info('未找到相近運動，可使用 Gemini 記錄。')
    if exercise_logs:
        ai_ex={x['exercise_log_id']:x for x in db.exercise_ai_details(date_str)}
        st.dataframe(pd.DataFrame([{'ID':r['id'],'運動':r['exercise_name'],
          '分鐘':(f"約 {ai_ex[r['id']]['duration_low_minutes']:g}–{ai_ex[r['id']]['duration_high_minutes']:g}（AI估算）"
              if r['id'] in ai_ex and ai_ex[r['id']]['duration_low_minutes'] is not None and ai_ex[r['id']]['duration_high_minutes'] is not None and ai_ex[r['id']]['intensity'] is not None and ai_ex[r['id']]['minutes']!=ai_ex[r['id']]['duration_low_minutes'] else r['minutes']) if r['minutes'] else '無法估算',
          'MET':f"約 {ai_ex[r['id']]['met_low'] or r['met']:g}–{ai_ex[r['id']]['met_high'] or r['met']:g}" if r['id'] in ai_ex else r['met'],
          '額外淨消耗(kcal)':f"約 {ai_ex[r['id']]['kcal_low']:g}–{ai_ex[r['id']]['kcal_high']:g}（AI估算）" if r['id'] in ai_ex and ai_ex[r['id']]['kcal_low'] is not None else (round(r['net_kcal'],1) if r['minutes'] else '無法估算')}
          for r in exercise_logs]),hide_index=True,use_container_width=True)
        remove=st.selectbox('刪除運動紀錄 ID',[r['id'] for r in exercise_logs],key='ex_remove')
        if st.button('刪除選取運動紀錄'):
            db.delete_log('exercise_logs',remove)
            st.rerun()
    else: st.info('當日沒有運動紀錄。')
    st.caption('重量訓練只有次數時，會以活動動作時間估算極粗略熱量範圍，未包含未提供的休息時間；不是完整訓練消耗。')
with tab3:
    st.subheader('營養素分析')
    if db.estimated_food_details(date_str):
        st.warning('當日含 Gemini 估算食物：下方的營養素包括 AI 預估值，非實測或核實營養標示；未記錄餐次仍無法計入。')
    a,b,c=st.columns(3)
    a.metric('蛋白質（含 AI 估算）',f'{protein:.1f} g')
    b.metric('碳水（含 AI 估算）',f'{carbs:.1f} g')
    c.metric('脂肪（含 AI 估算）',f'{fat:.1f} g')
    if protein+carbs+fat>0:
        nutr=pd.DataFrame({'營養素':['蛋白質','碳水化合物','脂肪'],'由巨量營養素估算熱量(kcal)':[protein*4,carbs*4,fat*9]}).set_index('營養素')
        st.bar_chart(nutr)
    st.subheader('今日改善建議')
    if db.estimated_food_details(date_str):
        st.info('此日含未核實的 AI 熱量估算，以下建議不使用不完整的營養素數據來判斷是否不足。')
        st.write('• 可依食物配料與份量補充資料以縮小熱量估算範圍；每日熱量總和僅供參考。')
    else:
        for tip in advise(consumed,target+extra,protein,profile['weight_kg'],len(food_logs),sum(x['category']=='蔬菜' for x in food_logs)):
            st.write('• '+tip)
    st.caption('食品標示熱量與 4/4/9 估算值可能有差異；一天的攝取也不能用來判斷長期體重變化。')
    detailed=build_detailed_report(date,profile,food_logs,exercise_logs,
        db.estimated_food_details(date_str),db.exercise_ai_details(date_str),
        db.get_context(date_str),db.history(),target,extra)
    st.markdown('### 🥗 詳細營養評估（資料驅動）')
    st.markdown(detailed)
    st.download_button('下載完整每日分析 Markdown',detailed,file_name=f'DietSense-detailed-{date_str}.md',mime='text/markdown',key='download_detailed')
    if st.button('✨ Gemini 產生營養師風格深入分析',key='detailed_ai'):
        with st.spinner('Gemini 正在依據已記錄資料撰寫詳細分析...'):
            try:
                st.session_state['dietitian_report']=gemini_dietitian_style_report(detailed,st.session_state.get('gemini_model',DEFAULT_MODEL))
                st.session_state['dietitian_report_date']=date_str
            except Exception as exc:st.error(f'Gemini 每日分析失敗：{exc}')
    if st.session_state.get('dietitian_report_date')==date_str and st.session_state.get('dietitian_report'):
        st.markdown('### Gemini 深入營養評估')
        st.markdown(st.session_state['dietitian_report'])
        st.download_button('下載 Gemini 深入分析',st.session_state['dietitian_report'],file_name=f'DietSense-Gemini-{date_str}.md',mime='text/markdown',key='download_dietitian')

with tab4:
    rows=db.history()
    if rows:
        df=pd.DataFrame(rows)
        df['date']=pd.to_datetime(df['log_date'])
        df=df.set_index('date').sort_index()
        st.line_chart(df[['consumed','exercise']].rename(columns={'consumed':'攝取熱量','exercise':'額外運動淨消耗'}))
        df['估計總消耗']=daily+df['exercise']
        st.dataframe(df[['log_date','consumed','exercise','估計總消耗']].rename(columns={'log_date':'日期','consumed':'已記錄攝取','exercise':'額外運動淨消耗'}),use_container_width=True)
        st.download_button('下載歷史 CSV',df.to_csv(index=False).encode('utf-8-sig'),file_name='daily_health_history.csv',mime='text/csv')
        st.caption('歷史總消耗目前使用「現有」個人設定回推，並非各日期當時的身體數據；第二版可加入體重與設定歷史。')
    else: st.info('建立紀錄後會顯示歷史趨勢。')


# V2 extensions: conservative AI parsing, confirmation gate, local context agent.
with tab5:
    st.subheader('Gemini 一鍵分析 → 本機食品混合檢索 → 營養換算 → 立即儲存')
    st.caption('Gemini 解析中文與份量；優先使用本機營養資料庫（精確／FTS5／可選 Embedding），Gemini 僅對模糊候選重排序；無可信匹配時才保留 Gemini 估算。無需手動選食品。')
    import os
    model=st.text_input('Gemini 模型 ID',value=os.getenv('GEMINI_MODEL',DEFAULT_MODEL),key='gemini_model',help='預設 gemini-3.8-flash；其他模型需確認 Google AI Studio 帳戶可使用。').strip()
    if not model:
        st.warning('請輸入 Gemini 模型 ID')
    has_catalog=catalog_available()
    if not has_catalog:
        st.info('公開版未附第三方營養資料庫；目前使用 Gemini 估算。匯入有授權的資料後即可啟用本機檢索，詳見 README。')
    use_local=st.checkbox('優先使用本機食品／運動資料庫',value=has_catalog,disabled=not has_catalog) and has_catalog
    use_embedding=st.checkbox('使用本機多語言 Embedding（需先建立索引）',value=has_catalog and os.getenv('USE_EMBEDDING','0')=='1',disabled=not has_catalog,help='預設使用 FTS5 與中文模糊比對；先安裝 requirements-embedding.txt 並執行 scripts/build_embeddings.py。') and has_catalog
    use_fs=st.checkbox('本機未匹配時使用 FatSecret Basic Free',value=os.getenv('FATSECRET_ENABLED','0')=='1')
    with st.expander('📚 已匯入的本機資料庫統計'):
        info=statistics()
        st.write('食品：',info['foods'],'；運動：',info['exercise'])
        st.caption(f'有 {info["ambiguous_units"]} 筆食品營養基準不明確，不會直接以每100克換算。')
    st.caption('若 FatSecret 未設定或查詢失敗，仍可使用 Gemini 估算。模型須由你的 Google AI Studio API 帳戶開通。')
    st.markdown('Food reference powered by [FatSecret](https://www.fatsecret.com/) · 僅查詢美國食品資料，台灣料理可能不完全相符。')
    input_text=st.text_area('描述今天吃的食物與運動',
        value='我中午喝了一杯奶茶400cc、一份炒飯',height=110,key='agent_input')
    st.info('預設採常見份量、甜度與料理方式；沒有品牌、食材或油量資訊時，熱量和營養素只代表可能的估算。')
    if st.button('✨ Gemini 分析並立即儲存',type='primary',key='auto_submit',disabled=not bool(model)):
        # An accidental re-click with unchanged text is blocked in the same session/day.
        import hashlib
        signature=hashlib.sha256((date_str+'\n'+model+'\n'+input_text.strip()).encode('utf-8')).hexdigest()
        if st.session_state.get('last_auto_signature')==signature:
            st.warning('這段文字本次已儲存，為避免重複紀錄沒有再寫入。要記錄另一餐請先修改文字。')
        else:
            with st.spinner('Gemini 正在分析、查詢並儲存...'):
                try:
                    result=auto_save_entry(input_text,date_str,profile['weight_kg'],model,use_fatsecret=use_fs,
                                           use_local_catalog=use_local,use_embedding=use_embedding)
                    st.session_state['last_auto_signature']=signature
                    st.session_state['last_auto_result']=result
                    st.session_state['last_auto_result_time']=dt.datetime.now().timestamp()
                    st.session_state['last_auto_day']=date_str
                    st.session_state.pop('ai_daily_report',None)
                    st.rerun()
                except Exception as exc:
                    st.error(f'未儲存：{exc}')
    latest=st.session_state.get('last_auto_result')
    # FatSecret responses are transient; do not keep them beyond 24 hours in memory.
    if latest and dt.datetime.now().timestamp()-st.session_state.get('last_auto_result_time',0)>23*3600:
        latest=dict(latest, fatsecret_preview=[None]*len(latest.get('fatsecret_preview',[])))
        st.session_state['last_auto_result']=latest
    if latest and st.session_state.get('last_auto_day')==date_str:
        st.success(f'已自動儲存 {len(latest["saved"]["food_ids"])} 筆飲食與 {len(latest["saved"]["exercise_ids"])} 筆運動至 SQLite。')
        parsed=latest['parsed']
        if parsed['foods']:
            st.markdown('#### 🍽️ 本次食物估算明細')
            st.dataframe(pd.DataFrame([{
                '餐次':x['meal'] or '未指定','食物':x['name'],'份量':x['serving'],
                '預估重量(g)':x['estimated_grams'],
                '熱量區間(kcal)':f"{x['kcal_low']:g}–{x['kcal_high']:g}",
                '熱量中點(kcal)':round((x['kcal_low']+x['kcal_high'])/2,1),
                '蛋白質(g)':x['protein_g'],'脂肪(g)':x['fat_g'],
                '碳水(g)':x['carbs_g'],'估算假設':x['assumptions']
            } for x in parsed['foods']]),hide_index=True,use_container_width=True)
            totals=latest['totals']
            st.markdown(f"**本次合計：{totals['weight_g']:g} g · 約 {totals['kcal_mid']:g} kcal（{totals['kcal_low']:g}–{totals['kcal_high']:g}） · 蛋白質 {totals['protein_g']:g} g · 脂肪 {totals['fat_g']:g} g · 碳水 {totals['carbs_g']:g} g**")
        if parsed['exercises']:
            st.markdown('#### 🏋️ 本次運動紀錄')
            st.dataframe(pd.DataFrame([{
                '運動':e['name'],'負重(kg)':e['load_kg'],'次數':e['reps'],
                '組數':e['sets'],
                '時間(分) 約':f"{e['duration_low_minutes']:g}–{e['duration_high_minutes']:g}" if e['duration_low_minutes'] is not None else '無法估算',
                '淨消耗(kcal) 約':(lambda r: f'{r[0]:g}–{r[1]:g}' if r else '無法估算')(estimate_exercise_range(e,profile['weight_kg'])),
                '估算假設':e['assumptions']
            } for e in parsed['exercises']]),hide_index=True,use_container_width=True)
        if parsed['notes']: st.caption('Gemini 補充：'+parsed['notes'])
        if latest.get('warnings'):
            for warning in latest['warnings']: st.info(warning)
        if any(latest.get('local_preview') or []):
            st.markdown('#### 📚 本機食品資料庫匹配（非 Gemini 自行編造數值）')
            st.dataframe(pd.DataFrame([{'輸入食品':f['name'],'匹配食品':p['name'],
                '資料來源':p['source'],'基準':p['unit'],'每基準熱量':p['kcal'],
                '蛋白質':p['protein'],'脂肪':p['fat'],'碳水':p['carbs'],
                '檢索分數（非機率）':p['score']}
                for f,p in zip(parsed['foods'],latest['local_preview']) if p]),hide_index=True,use_container_width=True)
            st.caption('本機資料庫數值依估計重量換算；±10% 僅為示意區間，實際配方與份量可能更不確定。')
        if any(latest.get('fatsecret_preview') or []):
            st.markdown('#### 🔎 FatSecret 即時參考（不會永久儲存營養數值）')
            rows=[]
            for food,reference,preview in zip(parsed['foods'],latest['references'],latest['fatsecret_preview']):
                if not preview: continue
                serving=preview.get('serving') or {}
                rows.append({'Gemini 食物':food['name'],'FatSecret 食品':preview['food_name'],
                    '資料庫份量':serving.get('serving_description'),'資料庫熱量(kcal)':serving.get('calories'),
                    '蛋白質(g)':serving.get('protein'),'脂肪(g)':serving.get('fat'),
                    '碳水(g)':serving.get('carbohydrate'),'匹配':preview['match_confidence']})
            if rows: st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
            scaled=[]
            for food,preview in zip(parsed['foods'],latest['fatsecret_preview']):
                if not preview or not preview.get('scaled_to_gemini_mass'): continue
                a=preview['scaled_to_gemini_mass']
                scaled.append({'食物':food['name'],'假設重量(g)':food['estimated_grams'],
                    'FatSecret 參考熱量(kcal)':a['calories'],'蛋白質(g)':a['protein'],
                    '脂肪(g)':a['fat'],'碳水(g)':a['carbohydrate']})
            if scaled:
                st.markdown('**按 Gemini 假設重量換算的 FatSecret 即時比較（僅供參考）**')
                st.dataframe(pd.DataFrame(scaled),hide_index=True,use_container_width=True)
            st.caption('資料庫數值依標準份量，僅對 g 份量做線性換算；食物配方可能不同。FatSecret 數值不寫入 SQLite，已儲存的總量來自 Gemini 獨立估算。')
        st.caption('若判斷錯誤，可到飲食／運動紀錄分頁刪除後重輸。相同文字在同一日期同一工作階段會阻擋重複儲存；重新啟動後不保證跨工作階段去重。')
    saved_estimates=db.estimated_food_details(date_str)
    if saved_estimates:
        st.markdown('### 已記錄的 AI 食物估算')
        st.dataframe(pd.DataFrame([{'食物':x['food_name'],'份量':x['serving'],
            '下限 kcal':x['kcal_low'],'上限 kcal':x['kcal_high'],
            '中點 kcal':x['kcal'],'來源':x['source'],'本機匹配名稱':x.get('catalog_name') or '—','預估重量(g)':x['estimated_grams'],'蛋白質(g) 約':x['protein_g'],
            '碳水(g) 約':x['carbs_g'],'脂肪(g) 約':x['fat_g']} for x in saved_estimates]),hide_index=True,use_container_width=True)
    ex_details=db.exercise_ai_details(date_str)
    if ex_details:
        st.markdown('### 已記錄的 AI 運動')
        st.dataframe(pd.DataFrame([{'運動':x['exercise_name'],'負重(kg)':x['load_kg'],
            '次數':x['reps'],'組數':x['sets'],
            '時間(分)':f"約 {x['duration_low_minutes']:g}–{x['duration_high_minutes']:g}" if x['duration_low_minutes'] is not None else '無法估算',
            'MET預估範圍':f"{x['met_low']:g}–{x['met_high']:g}" if x['met_low'] is not None else '無法估算',
            '運動淨消耗(kcal)':f"約 {x['kcal_low']:g}–{x['kcal_high']:g}" if x['kcal_low'] is not None else '無法估算'}
            for x in ex_details]),hide_index=True,use_container_width=True)

with tab6:
    st.subheader('Proactive Agent + Context Awareness')
    st.caption('提醒與建議只根據你主動提供的紀錄與情境，不會假設未記錄的日子沒有吃東西。')
    previous=db.get_context(date_str)
    with st.form('context_form'):
        busy=st.checkbox('今天行程繁忙',value=bool(previous.get('busy',False)))
        eating_out=st.checkbox('今天有外食',value=bool(previous.get('eating_out',False)))
        sleep=st.number_input('昨晚睡眠時間（小時；0 表示不提供）',min_value=0.,max_value=24.,
                              value=float(previous.get('sleep_hours') or 0.),step=0.5)
        note=st.text_area('額外生活情境（僅儲存在本機，不送給 AI）',
                          value=previous.get('note',''),max_chars=500)
        if st.form_submit_button('儲存今日情境'):
            db.save_context(date_str,busy,eating_out,sleep if sleep>0 else None,note)
            st.rerun()
    prefs=db.get_preferences()
    with st.form('prefs'):
        remind=st.checkbox('允許在我開啟 App 時顯示溫和提醒',value=bool(prefs['proactive_enabled']))
        hour=st.slider('每日提醒時間（本機小時）',0,23,int(prefs['preferred_reminder_hour']))
        if st.form_submit_button('儲存提醒設定'):
            db.save_preferences(remind,hour)
            st.rerun()
    context=db.get_context(date_str)
    suggestions=analyze_context(date,profile,food_logs,exercise_logs,db.history(),context,target+extra)
    st.write('### 今日情境建議')
    for idx,msg in enumerate(suggestions):
        with st.container(border=True):
            st.markdown(f'**{msg["reason"]}** — {msg["suggestion"]}')
            if st.button('這個建議有幫助',key=f'helpful_{idx}'):
                db.save_feedback(date_str,msg['reason'],'helpful')
                st.success('已保存回饋')
            if st.button('這個建議不適合我',key=f'nothelpful_{idx}'):
                db.save_feedback(date_str,msg['reason'],'not_helpful')
                st.success('已保存回饋')
    # In-app only, no background processes and no external notifications.
    if prefs['proactive_enabled'] and date==dt.date.today() and dt.datetime.now().hour>=int(prefs['preferred_reminder_hour']):
        if not food_logs:
            st.info('主動提醒：目前尚無今日飲食紀錄。若方便，可以補記；不需要為了追蹤而刻意改變飲食。')
        elif not exercise_logs:
            st.info('主動提醒：今天尚未記錄額外運動；若已完成活動，可以補記。')
    report=build_detailed_report(date,profile,food_logs,exercise_logs,
        db.estimated_food_details(date_str),db.exercise_ai_details(date_str),context,
        db.history(),target,extra)
    unestimated=[x for x in db.exercise_ai_details(date_str) if x['kcal_low'] is None]
    if unestimated:
        report += '\n\n## 尚未估算消耗的運動\n' + ''.join(f'- {x["exercise_name"]}：{x["load_kg"] if x["load_kg"] is not None else "未知"} kg、{x["reps"] if x["reps"] is not None else "未知"} 次、{x["sets"] if x["sets"] is not None else "未知"} 組（未提供足夠資料估算熱量）\n' for x in unestimated)
    estimates=db.estimated_food_details(date_str)
    if estimates:
        low=sum(x['kcal_low'] for x in estimates)
        high=sum(x['kcal_high'] for x in estimates)
        report += f'\n\n## AI 估算範圍\n- 共 {len(estimates)} 筆 AI 估算，合計約 {low:,.0f}–{high:,.0f} kcal。\n- App 目前以估算區間中點納入總攝取統計；不是實測數值。\n- 這些品項的重量與三大營養素由 AI 估算，無實測依據；請勿將估算視為確切營養標示。'
    st.write('### 可追溯的每日報告')
    st.markdown(report)
    st.download_button('下載本機規則式日報',report,file_name=f'dietsense-{date_str}.md')
    st.caption('AI 估算不等於核實數據，僅作為飲食與活動紀錄參考。按下以下按鈕才會將日報摘要送給 Google Gemini API 潤飾。')
    if st.button('交由 Gemini 產生營養師風格詳細報告（不修改數值來源）'):
        try:
            result=gemini_dietitian_style_report(report,st.session_state.get('gemini_model',DEFAULT_MODEL))
            st.session_state['ai_daily_report']=result
        except Exception as exc:
            st.error(f'報告生成失敗：{exc}')
    if st.session_state.get('ai_daily_report'):
        st.markdown('### AI 整理版（請與上方數值對照）')
        st.markdown(st.session_state['ai_daily_report'])
