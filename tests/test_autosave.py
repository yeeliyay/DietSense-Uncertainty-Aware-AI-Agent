import unittest, tempfile, json
from pathlib import Path
from unittest.mock import patch
from core import database as db
from core.auto_log import auto_save_entry, estimate_meal_totals, _validate_complete, parse_with_gemini

class AutoSaveTests(unittest.TestCase):
    def setUp(self):
        patcher=patch('core.auto_log.FatSecretClient')
        fake=patcher.start()
        fake.return_value.configured=False
        self.addCleanup(patcher.stop)
        from core import catalog
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher=patch.object(catalog,'CATALOG',Path(folder.name)/'missing.sqlite')
        patcher.start()
        self.addCleanup(patcher.stop)

    SAMPLE={'foods':[
      {'name':'奶茶','meal':'午餐','serving':'400cc','kcal_low':160,'kcal_high':280,
       'estimated_grams':400,'protein_g':2,'carbs_g':38,'fat_g':9,
       'assumptions':'市售含糖奶茶，體積按約1g/mL估重'},
      {'name':'炒飯','meal':'午餐','serving':'1份','kcal_low':600,'kcal_high':820,
       'estimated_grams':350,'protein_g':23,'carbs_g':93,'fat_g':26,
       'assumptions':'一般肉絲蛋炒飯'}], 'exercises':[], 'notes':''}
    def test_totals(self):
        a=_validate_complete(self.SAMPLE)
        t=estimate_meal_totals(a['foods'])
        self.assertEqual(t['weight_g'],750)
        self.assertEqual(t['protein_g'],25)
        self.assertEqual(t['carbs_g'],131)
        self.assertEqual(t['fat_g'],35)
        self.assertEqual(t['kcal_mid'],930)
    def test_missing_macro_rejected(self):
        data=json.loads(json.dumps(self.SAMPLE))
        data['foods'][0].pop('protein_g')
        with self.assertRaisesRegex(ValueError,'缺少估算欄位'):_validate_complete(data)
    def test_one_action_atomic_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
          with patch.object(db,'DB',Path(tmp)/'test.db'):
            db.init(); db.save_user('test',23,'male',170,70,1.2,'維持體重')
            result=auto_save_entry('一杯奶茶和一份炒飯','2026-12-09',70,parser=lambda text,model:self.SAMPLE)
            self.assertEqual(len(result['saved']['food_ids']),2)
            rows=db.estimated_food_details('2026-12-09')
            self.assertEqual(len(rows),2)
            self.assertEqual(sum(x['estimated_grams'] for x in rows),750)
            self.assertEqual(sum(x['protein_g'] for x in rows),25)
    def test_incomplete_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
          with patch.object(db,'DB',Path(tmp)/'test.db'):
            db.init(); db.save_user('test',23,'male',170,70,1.2,'維持體重')
            data=json.loads(json.dumps(self.SAMPLE));data['foods'][0]['fat_g']=None
            with self.assertRaises(ValueError):
              auto_save_entry('奶茶','2026-12-09',70,parser=lambda text,model:data)
            self.assertEqual(db.logs('food_logs','2026-12-09'),[])
    def test_mixed_auto_save(self):
        with tempfile.TemporaryDirectory() as tmp:
          with patch.object(db,'DB',Path(tmp)/'test.db'):
            db.init();db.save_user('test',23,'male',170,70,1.2,'維持體重')
            mixed={**self.SAMPLE,'exercises':[{'name':'胸推','reps':10,'sets':3,'load_kg':30}]}
            result=auto_save_entry('午餐奶茶炒飯 胸推','2026-12-09',70,parser=lambda text,model:mixed)
            self.assertEqual(len(result['saved']['exercise_ids']),1)

if __name__=='__main__': unittest.main()
