"""Optional local multilingual E5 embeddings; no paid embedding API required.

Build once: python scripts/build_embeddings.py
Requires: python -m pip install -r requirements-embedding.txt
Model weights download from Hugging Face on first build (internet required).
"""
# This module uses PyTorch sentence-transformers only. Disable TensorFlow
# auto-detection before importing transformers to avoid conflicting global
# tensorflow / tensorflow-cpu installations on Windows Python.
import os
os.environ["USE_TF"] = "0"
os.environ.setdefault("USE_TORCH", "1")

from pathlib import Path
from functools import lru_cache

ROOT=Path(__file__).resolve().parents[1]
INDEX=ROOT/'data'/'food_embeddings_e5_small.npz'
MODEL='intfloat/multilingual-e5-small'


def build_index():
    import numpy as np
    from sentence_transformers import SentenceTransformer
    from .catalog import connection
    with connection() as con:
        rows=con.execute('SELECT id,name,aliases FROM food_catalog ORDER BY id').fetchall()
    if not rows:
        raise ValueError('食品資料庫沒有可建立向量的食品，請先匯入資料')
    model=SentenceTransformer(MODEL)
    descriptions=['passage: '+r['name']+('；別名：'+r['aliases'] if r['aliases'] else '') for r in rows]
    vectors=model.encode(descriptions,batch_size=32,normalize_embeddings=True,show_progress_bar=True)
    INDEX.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(INDEX,ids=np.asarray([r['id'] for r in rows],dtype=np.int32),vectors=np.asarray(vectors,dtype=np.float32))
    return len(rows)


@lru_cache(maxsize=1)
def _load_index():
    import numpy as np
    from sentence_transformers import SentenceTransformer
    if not INDEX.exists():
        raise FileNotFoundError('請先執行 python scripts/build_embeddings.py')
    with np.load(INDEX) as data:
        ids=data['ids'].copy(); vectors=data['vectors'].copy()
    return ids,vectors,SentenceTransformer(MODEL)


def semantic_food_scores(query,limit=40):
    import numpy as np
    ids,vectors,model=_load_index()
    vector=model.encode(['query: '+query],normalize_embeddings=True)[0]
    scores=vectors @ vector
    indexes=np.argsort(scores)[-limit:][::-1]
    return [(int(ids[i]),float(scores[i])) for i in indexes]
