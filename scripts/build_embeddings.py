from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.embedding_index import build_index
print('建立本機多語言 Embedding 索引（首次需下載模型）...')
print('已建立食品向量：',build_index(),'筆')
