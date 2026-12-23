import datetime
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import database as db
from core import catalog
from core.catalog import search_food, search_exercise, estimate_from_food, statistics
from core.auto_log import auto_save_entry
from core.daily_analysis import build_detailed_report
from scripts.build_catalog import build_catalog


class V8CatalogTests(unittest.TestCase):
    def setUp(self):
        # Synthetic records for software tests ONLY; never imported by the app.
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder=Path(self.tmp.name)
        foods=folder/'foods.csv'
        foods.write_text(
            'source,source_row,name,aliases,kcal,protein,fat,carbs,unit\n'
            'TEST,1,測試食品甲,測試別名,100,10,2,10,100g\n'
            'TEST,2,測試飲料,,40,1,1,6,100ml\n'
            'TEST,3,測試不明單位,,70,2,2,10,ambiguous\n'
            'TEST,4,全脂測試奶,,60,3,3,5,100g\n'
            'TEST,5,低脂測試奶,,40,3,1,5,100g\n',
            encoding='utf-8')
        exercise=folder/'exercise.csv'
        exercise.write_text('source,source_row,name,met\nTEST,1,測試運動,4.5\n',encoding='utf-8')
        path=build_catalog(folder/'catalog.sqlite',foods,exercise)
        patcher=patch.object(catalog,'CATALOG',path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_catalog_sources_and_counts(self):
        s=statistics()
        self.assertEqual(s['foods'],{'TEST':5})
        self.assertEqual(s['exercise'],{'TEST':1})
        self.assertEqual(s['ambiguous_units'],1)

    def test_no_catalog_graceful_fallback(self):
        with patch.object(catalog,'CATALOG',Path(self.tmp.name)/'missing.sqlite'):
            self.assertFalse(catalog.catalog_available())
            self.assertEqual(search_food('測試食品甲'),[])
            self.assertEqual(search_exercise('測試運動'),[])
            self.assertEqual(statistics()['foods'],{})

    def test_alias_and_fts(self):
        self.assertEqual(search_food('測試別名')[0]['name'],'測試食品甲')
        with catalog.connection() as con:
            self.assertEqual(con.execute("SELECT count(*) FROM food_fts WHERE food_fts MATCH ?",('測試別名',)).fetchone()[0],1)

    def test_import_existing_database_refused(self):
        with self.assertRaises(FileExistsError):
            build_catalog(catalog.CATALOG)

    def test_exact_food_and_100g_scaling(self):
        r=search_food('測試食品甲',3)[0]
        self.assertEqual(r['name'],'測試食品甲')
        self.assertEqual(r['unit'],'100g')
        est=estimate_from_food(r,150,'150克')
        self.assertAlmostEqual(est['protein_g'],round(r['protein']*1.5,1))
        self.assertLess(est['kcal_low'],est['kcal_high'])

    def test_ambiguous_and_volume_not_guessed(self):
        rows=search_food('測試飲料',3)
        self.assertEqual(rows[0]['unit'],'100ml')
        self.assertIsNone(estimate_from_food(rows[0],100,'100g'))
        self.assertIsNotNone(estimate_from_food(rows[0],100,'100ml'))
        amb=next(x for x in search_food('測試不明單位',6) if x['unit']=='ambiguous')
        self.assertIsNone(estimate_from_food(amb,400,'400cc'))

    def test_lowfat_not_fullfat(self):
        candidates=search_food('低脂測試奶',10)
        self.assertFalse(any(r['name']=='全脂測試奶' for r in candidates))

    def test_exercise_met(self):
        r=search_exercise('測試運動',3)[0]
        self.assertEqual(r['met'],4.5)

    def test_autosave_catalog_source_no_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(db,'DB',Path(td)/'test.db'):
                db.init()
                db.save_user('test',23,'male',170,70,1.2,'維持體重')
                def parser(text,model):
                    return ({'foods':[{'name':'測試食品甲','meal':'早餐','serving':'150克',
                      'estimated_grams':150,'protein_g':9,'fat_g':2,'carbs_g':80,
                      'kcal_low':350,'kcal_high':550,'assumptions':'一般份量'}],
                      'exercises':[]},['barley'])
                res=auto_save_entry('早餐測試食品甲150克','2026-12-13',70,parser=parser,use_fatsecret=False)
                self.assertEqual(len(res['saved']['food_ids']),1)
                self.assertIsNotNone(res['local_references'][0])
                logs=db.estimated_food_details('2026-12-13')
                self.assertEqual(logs[0]['source'],'local_catalog')
                self.assertEqual(logs[0]['catalog_source'],'TEST')
                self.assertEqual(len(db.logs('food_logs','2026-12-13')),1)

    def test_detailed_report_no_missing_meal_assumption(self):
        day=datetime.date(2026,12,13)
        report=build_detailed_report(day,{'weight_kg':70,'goal':'維持體重'},[],[],[],[],{},[],2000,0)
        self.assertIn('未記錄不代表沒有吃',report)
        self.assertIn('## 10. 今日可執行的改善方向',report)
        self.assertIn('無法定量判定',report)

    def test_deprecated_overwrite_removed(self):
        self.assertFalse(hasattr(db,'update_existing_estimates'))


if __name__=='__main__':unittest.main()
