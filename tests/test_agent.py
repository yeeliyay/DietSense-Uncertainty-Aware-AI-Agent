import unittest
import datetime as dt
from core.agent import offline_parse, match_food, match_activity, _validate
from core.context_agent import analyze_context, daily_report

class AgentTests(unittest.TestCase):
    def test_offline_explicit_amounts(self):
        p=offline_parse('雞胸肉150克、白飯200克、慢跑30分鐘')
        self.assertEqual(len(p['foods']),2)
        self.assertEqual(p['foods'][0]['grams'],150)
        self.assertEqual(p['exercises'][0]['duration_minutes'],30)

    def test_no_fabricated_portion(self):
        p=offline_parse('我吃了雞胸肉和一碗飯')
        self.assertEqual(p['foods'],[])

    def test_invalid_amounts_rejected(self):
        with self.assertRaises(ValueError):
            _validate({'foods':[{'name':'白飯','grams':-10}]})

    def test_activity(self):
        self.assertEqual(match_activity('慢跑')[1],8.)

    def test_advice_no_deficit_inference(self):
        d=dt.date(2026,12,9)
        notes=analyze_context(d,{},[],[],[],{'busy':1})
        self.assertTrue(any('未記錄' in s['suggestion'] for s in notes))
        report=daily_report(d,[],[],[],{},notes)
        self.assertIn('未記錄不視為 0 kcal',report)

if __name__=='__main__': unittest.main()
