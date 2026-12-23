import os
import unittest
from unittest.mock import patch
from core.gemini_client import response_text


class ApiError(Exception):
    pass


class FakeClient:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.models = self
        self.calls = 0
    def generate_content(self, **kwargs):
        self.calls += 1
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return type('Response', (), {'text': outcome})()


class RetryTests(unittest.TestCase):
    def test_retry_503_and_keep_same_model(self):
        c = FakeClient([ApiError('503 UNAVAILABLE high demand'), '報告完成'])
        with patch.dict(os.environ, {'GEMINI_503_RETRIES': '2'}), patch('core.gemini_client.time.sleep') as sleep:
            self.assertEqual(response_text('system', 'daily', model='gemini-3.8-flash', client=c), '報告完成')
        self.assertEqual(c.calls, 2)
        self.assertEqual(sleep.call_count, 1)

    def test_503_exhausted_has_actionable_message(self):
        c = FakeClient([ApiError('503 UNAVAILABLE') for _ in range(3)])
        with patch.dict(os.environ, {'GEMINI_503_RETRIES': '2'}), patch('core.gemini_client.time.sleep'):
            with self.assertRaisesRegex(RuntimeError, '已自動重試 2 次'):
                response_text('system', 'daily', client=c)
        self.assertEqual(c.calls, 3)

    def test_400_does_not_retry(self):
        c = FakeClient([ApiError('400 INVALID_ARGUMENT')])
        with patch('core.gemini_client.time.sleep') as sleep:
            with self.assertRaisesRegex(ApiError, '400'):
                response_text('system', 'daily', client=c)
        self.assertEqual(c.calls, 1)
        sleep.assert_not_called()

    def test_429_does_not_retry(self):
        c = FakeClient([ApiError('429 RESOURCE_EXHAUSTED')])
        with patch('core.gemini_client.time.sleep') as sleep:
            with self.assertRaisesRegex(RuntimeError, '配額'):
                response_text('system', 'daily', client=c)
        self.assertEqual(c.calls, 1)
        sleep.assert_not_called()

    def test_retry_can_be_disabled(self):
        c = FakeClient([ApiError('503 UNAVAILABLE')])
        with patch.dict(os.environ, {'GEMINI_503_RETRIES': '0'}), patch('core.gemini_client.time.sleep') as sleep:
            with self.assertRaisesRegex(RuntimeError, '已自動重試 0 次'):
                response_text('system', 'daily', client=c)
        self.assertEqual(c.calls, 1)
        sleep.assert_not_called()


if __name__ == '__main__':
    unittest.main()
