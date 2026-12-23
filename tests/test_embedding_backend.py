import os
import unittest
from core import embedding_index

class EmbeddingBackendTests(unittest.TestCase):
    def test_tf_disabled_for_embedding_module(self):
        self.assertEqual(os.environ.get("USE_TF"), "0")
        self.assertEqual(os.environ.get("USE_TORCH"), "1")
        self.assertEqual(embedding_index.MODEL, "intfloat/multilingual-e5-small")

if __name__ == "__main__":
    unittest.main()
