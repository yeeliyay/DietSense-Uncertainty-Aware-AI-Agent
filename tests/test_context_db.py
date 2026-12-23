import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import database as db

class ContextDatabaseTests(unittest.TestCase):
    def test_context_and_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(db,'DB',Path(tmp)/'test.db'):
                db.init()
                db.save_user('test',23,'male',170.,70.,1.2,'維持體重')
                db.save_context('2026-12-09',True,True,5.5,'外食')
                self.assertEqual(db.get_context('2026-12-09')['sleep_hours'],5.5)
                db.save_preferences(True,20)
                self.assertEqual(db.get_preferences()['preferred_reminder_hour'],20)
                db.save_feedback('2026-12-09','忙碌','helpful')

if __name__ == '__main__': unittest.main()
