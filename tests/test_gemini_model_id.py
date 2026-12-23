import unittest
from core.gemini_client import normalize_model_id, response_json

class GeminiModelIdTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(normalize_model_id('gemini-3.8-flash'), 'gemini-3.8-flash')
        self.assertEqual(normalize_model_id(' models/gemini-3.8-flash '), 'gemini-3.8-flash')
        self.assertEqual(normalize_model_id('models/models/gemini-3.8-flash'), 'gemini-3.8-flash')
    def test_legacy_model_still_accepted(self):
        self.assertEqual(normalize_model_id('gemini-2.5-flash'), 'gemini-2.5-flash')

    def test_invalid(self):
        for text in ('Gemini 3.8 Flash','GEMINI_MODEL=gemini-3.8-flash', 'https://example.com', ''):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, '模型 ID 格式錯誤'):
                normalize_model_id(text)
    def test_invalid_does_not_call_api(self):
        class FakeClient:
            class Models:
                def generate_content(self, **kwargs):
                    raise AssertionError('API must not be called')
            models = Models()
        with self.assertRaises(ValueError):
            response_json('instruction','text',model='Gemini 3.8 Flash',client=FakeClient())

if __name__ == '__main__':
    unittest.main()
