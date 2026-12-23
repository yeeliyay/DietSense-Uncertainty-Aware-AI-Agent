"""Offline food/activity catalog from user-provided workbooks.

Exact/substring/fuzzy + SQLite FTS5, optionally multilingual E5 embeddings.
Source units are never silently converted from ml to g.
"""
from pathlib import Path
from difflib import SequenceMatcher
import re
import sqlite3
import unicodedata
from contextlib import contextmanager

CATALOG = Path(__file__).resolve().parents[1] / 'data' / 'nutrition_catalog.sqlite'


@contextmanager
def connection():
    if not CATALOG.is_file():
        raise FileNotFoundError('找不到 data/nutrition_catalog.sqlite；請匯入有授權的營養資料，詳見 README.md')
    c = sqlite3.connect(CATALOG.resolve().as_uri()+'?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    try:
        yield c
    finally:
        c.close()


def catalog_available():
    return CATALOG.is_file()


def normalize(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(s or '')).lower()).strip()


def _aliases(row):
    return [x.strip() for x in re.split(r'[,，、;/；|]', row.get('aliases') or '') if len(x.strip()) > 1]


def _score(query, row):
    q = normalize(query)
    name = normalize(row['name'])
    if not q or not name:
        return 0.0
    if q == name:
        return 1.0
    if any(q == normalize(a) for a in _aliases(row)):
        return .99
    if any(term in q and term not in name for term in ('低脂','全脂','無糖','低糖','脫脂')):
        return 0.0
    if any(term in name and term not in q for term in ('低脂','全脂','無糖','脫脂')):
        return 0.0
    if q in name or name in q:
        # Do not treat "低脂牛奶" and "全脂牛奶" as exact.
        return .78 if len(q) >= 2 and len(name) >= 2 else .45
    return SequenceMatcher(None, q, name).ratio() * .78


def _fts_rows(con, table, query, limit):
    fts = 'food_fts' if table == 'food_catalog' else 'exercise_fts'
    # Quote user query as literal FTS phrase; never interpolate user text in SQL.
    safe = str(query or '').replace('"', '""').strip()
    if not safe:
        return []
    try:
        return [dict(x) for x in con.execute(
            f'SELECT t.* FROM {fts} x JOIN {table} t ON t.id=x.rowid WHERE {fts} MATCH ? LIMIT ?',
            ('"'+safe+'"', limit))]
    except sqlite3.OperationalError:
        return []


def search_food(query, limit=8, embedding=False, candidate_limit=24):
    """Hybrid retrieval: lexical + FTS + optional cached E5 semantic index.

    Returns catalog candidates with *search* scores, not probabilities.
    """
    query = str(query or '').strip()[:120]
    if not query or not catalog_available():
        return []
    with connection() as con:
        # 7.7k rows is intentionally small; full scan handles Chinese without tokenizer plugins.
        rows = [dict(r) for r in con.execute('SELECT * FROM food_catalog')]
        scores = {r['id']: _score(query, r) for r in rows}
        for row in _fts_rows(con, 'food_catalog', query, 100):
            scores[row['id']] = max(scores[row['id']], .91)
        if embedding:
            try:
                from .embedding_index import semantic_food_scores
                for ident, similarity in semantic_food_scores(query, limit=max(30, candidate_limit)):
                    # Embedding similarity is not a calibrated confidence/probability.
                    scores[ident] = max(scores.get(ident, 0), max(0, similarity) * .82)
            except (ImportError, FileNotFoundError, RuntimeError, ValueError):
                pass  # optional embedding never breaks the core application
        found = sorted(rows, key=lambda r: (scores[r['id']], r['unit']!='ambiguous', r['source']=='TFDA_2025'), reverse=True)
        result=[]
        for row in found:
            s=scores[row['id']]
            if s < .42:
                break
            row['score']=round(s, 4)
            result.append(row)
            if len(result)>=limit:
                break
        return result


def search_exercise(query, limit=5):
    query = str(query or '').strip()[:120]
    if not query or not catalog_available():
        return []
    with connection() as con:
        rows=[dict(r) for r in con.execute('SELECT * FROM exercise_catalog')]
        ranked=[]
        for r in rows:
            s=max(_score(query,r),_score(query,{'name':r.get('name_en') or '', 'aliases':''}))
            if s>=.48:
                r['score']=round(s,4)
                ranked.append(r)
        return sorted(ranked,key=lambda r:r['score'],reverse=True)[:limit]


def estimate_from_food(row, grams, original_serving='', original_name=''):
    """Convert only when unit is unambiguous; no guessed density for 100ml."""
    grams=float(grams)
    if grams<=0:
        return None
    unit=row['unit']
    if unit=='ambiguous':
        return None
    if unit=='100ml':
        # Convert using stated volume only, never infer volume from mass.
        match=re.search(r'(\d+(?:\.\d+)?)\s*(?:ml|mL|cc|毫升)',str(original_serving),re.I)
        if not match:
            return None
        amount=float(match.group(1))
        note=f'依明確輸入 {amount:g} mL 計算；資料庫每100mL'
    else:
        amount=grams
        note=f'依估計重量 {grams:g} g 計算；資料庫每100g'
    if amount<=0 or amount>5000:
        return None
    ratio=amount/100
    kcal=round(row['kcal']*ratio,1)
    if kcal<=0:
        return None
    return {'name':original_name or row['name'],'kcal_low':round(max(0.1,kcal*.90),1),
            'kcal_high':round(kcal*1.10,1),'estimated_grams':grams,
            'protein_g':round(row['protein']*ratio,1),'carbs_g':round(row['carbs']*ratio,1),
            'fat_g':round(row['fat']*ratio,1),'assumptions':f'{note}；以資料庫數值為中心加上±10%示意估算區間，未包含料理與份量誤差。',
            'catalog_id':row['id'],'catalog_source':row['source'],'catalog_food_name':row['name'],
            'catalog_unit':row['unit'],'match_score':row.get('score')}


def statistics():
    if not catalog_available():
        return {'foods': {}, 'exercise': {}, 'ambiguous_units': 0}
    with connection() as c:
        foods=c.execute('SELECT source,COUNT(*) AS n FROM food_catalog GROUP BY source').fetchall()
        exercise=c.execute('SELECT source,COUNT(*) AS n FROM exercise_catalog GROUP BY source').fetchall()
        ambiguous=c.execute("SELECT COUNT(*) FROM food_catalog WHERE unit='ambiguous'").fetchone()[0]
    return {'foods':{r['source']:r['n'] for r in foods},'exercise':{r['source']:r['n'] for r in exercise},'ambiguous_units':ambiguous}
