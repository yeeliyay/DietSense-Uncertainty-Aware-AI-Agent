import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import database as db
from core.auto_log import auto_save_entry, parse_with_gemini
from core.fatsecret import FatSecretClient, extract_serving_preview
from core.gemini_client import response_json

SAMPLE={'foods':[{'name':'奶茶','meal':'午餐','serving':'400cc','estimated_grams':400,
        'protein_g':1.5,'carbs_g':38,'fat_g':10,'kcal_low':190,'kcal_high':300,
        'assumptions':'400cc 含糖奶茶，假設密度約1g/mL','search_query_en':'milk tea'},
        {'name':'炒飯','meal':'午餐','serving':'1份','estimated_grams':350,
        'protein_g':23,'carbs_g':93,'fat_g':26,'kcal_low':580,'kcal_high':820,
        'assumptions':'一般台式肉絲蛋炒飯','search_query_en':'fried rice'}],
        'exercises':[{'name':'胸推','load_kg':30,'reps':10,'sets':3}], 'notes':''}

class FakeResponse:
    def __init__(self, payload): self.text=json.dumps(payload,ensure_ascii=False)

class FakeModels:
    def __init__(self, values): self.values=iter(values); self.calls=[]
    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(next(self.values))

class FakeGemini:
    def __init__(self, values): self.models=FakeModels(values)

class FakeFS:
    configured=True
    def search(self,expression,limit=5):
        return [{'food_id':'123' if 'milk' in expression else '456',
                 'food_name':'Milk Tea' if 'milk' in expression else 'Fried Rice'}]
    def get_food(self,food_id):
        return {'food_name':'Milk Tea' if food_id=='123' else 'Fried Rice',
                'servings':{'serving':{'serving_id':'8','serving_description':'100 g',
                    'metric_serving_amount':'100','calories':'99','protein':'2','fat':'3','carbohydrate':'4'}}}

class V7Tests(unittest.TestCase):
    def setUp(self):
        from core import catalog
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher=patch.object(catalog,'CATALOG',Path(folder.name)/'missing.sqlite')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_json_response_model(self):
        c=FakeGemini([{'foods':[],'exercises':[]}])
        self.assertEqual(response_json('請解析食物','中午吃炒飯',client=c),{'foods':[],'exercises':[]})
        call=c.models.calls[0]
        self.assertEqual(call['config']['response_mime_type'],'application/json')
        self.assertEqual(call['contents'],'中午吃炒飯')
        self.assertTrue(call['model'].startswith('gemini-'))

    def test_parse_mixed_gemini(self):
        c=FakeGemini([SAMPLE])
        parsed,terms=parse_with_gemini('午餐奶茶炒飯，胸推30公斤10下3組',client=c)
        self.assertEqual(len(parsed['foods']),2)
        self.assertEqual(len(parsed['exercises']),1)
        self.assertEqual(terms,['milk tea','fried rice'])

    def test_basic_methods_restricted(self):
        fs=FatSecretClient('id','secret')
        with self.assertRaisesRegex(Exception,'不允許'):
            fs.request('foods.search.v6')

    def test_food_serving_preview(self):
        self.assertEqual(extract_serving_preview(FakeFS().get_food('123'),100)['calories'],'99')

    def test_one_click_with_reference_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(db,'DB',Path(tmp)/'test.db'):
                db.init();db.save_user('test',23,'male',170,70,1.2,'維持體重')
                judge={'matches':[{'index':0,'food_id':'123','confidence':'high'},
                                  {'index':1,'food_id':'456','confidence':'low'}]}
                with patch('core.auto_log.response_json',return_value=judge):
                    result=auto_save_entry('午餐奶茶炒飯 胸推','2026-12-12',70,
                        parser=lambda text,model:(SAMPLE,['milk tea','fried rice']),fs_client=FakeFS())
                self.assertEqual(len(result['saved']['food_ids']),2)
                self.assertEqual(len(result['saved']['exercise_ids']),1)
                with db.connect() as c:
                    refs=[dict(x) for x in c.execute('SELECT * FROM food_reference_ids')]
                    self.assertEqual(len(refs),1)
                    self.assertEqual(refs[0]['fatsecret_food_id'],'123')
                    # Transient FatSecret calories 99 must not appear in persisted Gemini diary.
                    rows=c.execute('SELECT kcal,protein,carbs,fat FROM food_logs').fetchall()
                    self.assertNotIn(99,[r['kcal'] for r in rows])
                    self.assertEqual(len(c.execute('SELECT * FROM food_ai_estimates').fetchall()),2)

    def test_full_gemini_pipeline_and_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(db, 'DB', Path(tmp)/'test.db'):
                db.init()
                db.save_user('test', 23, 'male', 170, 70, 1.2, '維持體重')
                c=FakeGemini([SAMPLE])
                result=auto_save_entry('午餐奶茶炒飯，胸推30公斤10下3組',
                    '2026-12-12',70,client=c,use_fatsecret=False)
                self.assertEqual(len(result['saved']['food_ids']),2)
                self.assertEqual(len(result['saved']['exercise_ids']),1)
                self.assertEqual(result['totals']['weight_g'],750)
                with db.connect() as conn:
                    sources=[r[0] for r in conn.execute('SELECT source FROM food_ai_estimates')]
                    self.assertEqual(sources,['gemini_estimate','gemini_estimate'])
                    exercise_source=conn.execute('SELECT source FROM exercise_ai_details').fetchone()[0]
                    self.assertEqual(exercise_source,'gemini_estimate')

    def test_gemini_quota_error_is_readable_and_not_saved(self):
        class QuotaModels:
            def generate_content(self,**kwargs):
                raise RuntimeError('429 RESOURCE_EXHAUSTED')
        class QuotaClient:
            models=QuotaModels()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(db, 'DB', Path(tmp)/'test.db'):
                db.init()
                db.save_user('test',23,'male',170,70,1.2,'維持體重')
                with self.assertRaisesRegex(RuntimeError,'配額'):
                    auto_save_entry('午餐炒飯','2026-12-12',70,client=QuotaClient(),use_fatsecret=False)
                self.assertEqual(db.logs('food_logs','2026-12-12'),[])

    def test_invalid_gemini_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(db,'DB',Path(tmp)/'test.db'):
                db.init();db.save_user('test',23,'male',170,70,1.2,'維持體重')
                broken=json.loads(json.dumps(SAMPLE));broken['foods'][0]['protein_g']=None
                with self.assertRaises(ValueError):
                    auto_save_entry('午餐奶茶','2026-12-12',70,parser=lambda t,m:broken,use_fatsecret=False)
                self.assertEqual(db.logs('food_logs','2026-12-12'),[])

if __name__=='__main__':unittest.main()
