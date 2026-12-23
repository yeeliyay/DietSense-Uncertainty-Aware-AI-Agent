"""Regression tests for Gemini Client lifetime (no real API calls)."""
import json
import os
import sys
import types
import unittest
from unittest.mock import patch
from core.gemini_client import response_json, response_text


class DummyResponse:
    text = '{"foods":[],"exercises":[]}'


class ManagedClient:
    created = []

    def __init__(self, api_key):
        self.api_key = api_key
        self.alive = True
        self.calls = []
        self.models = self
        self.__class__.created.append(self)

    def __enter__(self):
        assert self.alive
        return self

    def __exit__(self, *args):
        self.alive = False

    def generate_content(self, **kwargs):
        if not self.alive:
            raise RuntimeError('Cannot send a request, as the client has been closed.')
        self.calls.append(kwargs)
        return DummyResponse()


class GeminiLifecycleTests(unittest.TestCase):
    def test_owned_client_open_during_request_closed_afterward(self):
        ManagedClient.created.clear()
        fake_genai = types.ModuleType('google.genai')
        fake_genai.Client = ManagedClient
        fake_google = types.ModuleType('google')
        fake_google.genai = fake_genai
        with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}), patch.dict(os.environ, {'GEMINI_API_KEY': 'test-key'}):
            from google import genai
            # Force module resolution to the stub even when a Google namespace exists.
            with patch.object(sys.modules['google'], 'genai', fake_genai, create=True):
                self.assertEqual(response_json('請回傳 JSON', '炒飯'), {'foods': [], 'exercises': []})
                self.assertEqual(response_text('請說明', '炒飯'), DummyResponse.text)
        self.assertEqual(len(ManagedClient.created), 2)
        self.assertTrue(all(not c.alive for c in ManagedClient.created))
        self.assertTrue(all(len(c.calls) == 1 for c in ManagedClient.created))
        self.assertEqual(ManagedClient.created[0].calls[0]['config']['response_mime_type'], 'application/json')

    def test_injected_client_is_not_closed(self):
        supplied = ManagedClient('supplied')
        result = response_json('JSON', '奶茶', client=supplied)
        self.assertEqual(result['foods'], [])
        self.assertTrue(supplied.alive)

    def test_closed_injected_client_has_actionable_error(self):
        supplied = ManagedClient('supplied')
        supplied.alive = False
        with self.assertRaisesRegex(RuntimeError, '重新啟動 Streamlit'):
            response_json('JSON', '奶茶', client=supplied)


if __name__ == '__main__':
    unittest.main()
