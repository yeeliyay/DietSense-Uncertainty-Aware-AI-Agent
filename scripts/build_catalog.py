"""Build a local catalog from lawfully obtained, normalized CSV files.

No third-party data is downloaded or redistributed by this script.
"""
import argparse
import csv
import math
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOOD_FIELDS = ('source','source_row','external_id','name','aliases','kcal','protein','fat','carbs','unit','note')
EXERCISE_FIELDS = ('source','source_row','name','name_en','category','intensity','met','reference_weight_kg','reference_kcal_hour','note')


def rows(path, fields, kind):
    if path is None:
        return
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        required = {'source','source_row','name'} | ({'kcal','protein','fat','carbs','unit'} if kind == 'food' else {'met'})
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f'{path}: missing CSV columns: {sorted(required-set(reader.fieldnames or []))}')
        for line, record in enumerate(reader, 2):
            try:
                item = {k:(record.get(k) or '').strip() for k in fields}
                if not item['source'] or not item['name']:
                    raise ValueError('source and name are required')
                item['source_row'] = int(item['source_row'])
                if item['source_row'] < 1:
                    raise ValueError('source_row must be positive')
                numeric = ('kcal','protein','fat','carbs') if kind == 'food' else ('met','reference_weight_kg','reference_kcal_hour')
                for k in numeric:
                    if not item[k] and k.startswith('reference_'):
                        item[k] = None
                    else:
                        n = float(item[k])
                        if not math.isfinite(n) or n < 0:
                            raise ValueError(f'{k} must be finite and nonnegative')
                        item[k] = n
                if kind == 'food' and item['unit'] not in ('100g','100ml','ambiguous'):
                    raise ValueError('unit must be 100g, 100ml or ambiguous')
                if kind == 'exercise' and item['met'] <= 0:
                    raise ValueError('met must be positive')
                yield item
            except (ValueError, TypeError) as exc:
                raise ValueError(f'{path}, line {line}: {exc}') from exc


def build_catalog(output, food_csv=None, exercise_csv=None):
    output = Path(output)
    if output.exists():
        raise FileExistsError(f'{output} already exists; back up or move it first')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / 'catalog.sqlite'
        con = sqlite3.connect(staged)
        try:
            with con:
                con.executescript((ROOT/'catalog_schema.sql').read_text(encoding='utf-8'))
                for kind, path, fields in (('food',food_csv,FOOD_FIELDS),('exercise',exercise_csv,EXERCISE_FIELDS)):
                    if path is None:
                        continue
                    cols = ','.join(fields)
                    names = ','.join(':'+k for k in fields)
                    for item in rows(path, fields, kind):
                        con.execute(f'INSERT INTO {kind}_catalog({cols}) VALUES({names})', item)
                        con.execute('INSERT OR IGNORE INTO source_meta VALUES(?,?,?,?,?)',
                                    (item['source'], Path(path).name, '', 'User-supplied normalized CSV',
                                     'User must verify provenance and license; not validated by DietSense'))
                    con.execute(f"INSERT INTO {kind}_fts({kind}_fts) VALUES('rebuild')")
        finally:
            con.close()
        if output.exists():
            raise FileExistsError(output)
        staged.replace(output)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--foods', type=Path, help='Normalized food CSV')
    parser.add_argument('--exercise', type=Path, help='Normalized exercise CSV')
    parser.add_argument('--output', type=Path, default=ROOT/'data'/'nutrition_catalog.sqlite')
    args = parser.parse_args()
    if not args.foods and not args.exercise:
        parser.error('Provide --foods and/or --exercise')
    print('Built:', build_catalog(args.output, args.foods, args.exercise))
