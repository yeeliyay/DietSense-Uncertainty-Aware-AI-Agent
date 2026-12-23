"""FatSecret Basic OAuth2 food search/get. API responses stay in memory only.

Only food_id/serving_id may be persisted long term; do not cache other data.
"""
import os
import time
import requests

TOKEN_URL='https://oauth.fatsecret.com/connect/token'
REST_URL='https://platform.fatsecret.com/rest/server.api'

class FatSecretError(RuntimeError): pass

class FatSecretClient:
    def __init__(self, client_id=None, client_secret=None, session=None):
        self.client_id=client_id if client_id is not None else os.getenv('FATSECRET_CLIENT_ID','')
        self.client_secret=client_secret if client_secret is not None else os.getenv('FATSECRET_CLIENT_SECRET','')
        self.session=session or requests.Session()
        self._token=None
        self._expires=0

    @property
    def configured(self):
        return bool(self.client_id and self.client_secret)

    def token(self):
        if not self.configured:
            raise FatSecretError('未設定 FATSECRET_CLIENT_ID / FATSECRET_CLIENT_SECRET')
        if self._token and time.monotonic()<self._expires:
            return self._token
        try:
            resp=self.session.post(TOKEN_URL,auth=(self.client_id,self.client_secret),
                data={'grant_type':'client_credentials','scope':'basic'},timeout=12)
            resp.raise_for_status()
            data=resp.json()
            self._token=data['access_token']
            self._expires=time.monotonic()+max(0,int(data.get('expires_in',3600))-60)
            return self._token
        except (requests.RequestException,KeyError,ValueError) as exc:
            raise FatSecretError(f'FatSecret OAuth 失敗：{type(exc).__name__}') from exc

    def request(self, method, **params):
        if method not in ('foods.search','food.get.v5'):
            raise FatSecretError('Basic Free 模式不允許此 API 方法')
        try:
            r=self.session.get(REST_URL,
                headers={'Authorization':f'Bearer {self.token()}'},
                params={'method':method,'format':'json',**params},timeout=12)
            r.raise_for_status()
            data=r.json()
            if 'error' in data:
                raise FatSecretError(f'FatSecret API 錯誤：{data["error"]}')
            return data
        except (requests.RequestException,ValueError) as exc:
            raise FatSecretError(f'FatSecret 查詢失敗：{type(exc).__name__}') from exc

    def search(self, expression, limit=5):
        if not expression or len(expression)>100:
            raise ValueError('搜尋詞必須介於 1～100 字')
        payload=self.request('foods.search',search_expression=expression,max_results=min(max(1,limit),20))
        result=payload.get('foods',{}).get('food',[])
        if isinstance(result,dict): result=[result]
        return [{'food_id':str(f['food_id']), 'food_name':f.get('food_name',''),
                 'food_type':f.get('food_type',''), 'brand_name':f.get('brand_name','')}
                for f in result if f.get('food_id')]

    def get_food(self, food_id):
        if not str(food_id).isdigit(): raise ValueError('food_id 格式錯誤')
        return self.request('food.get.v5',food_id=str(food_id)).get('food',{})


def extract_serving_preview(food, target_grams=None):
    """Transient on-screen comparison; do not write the result to a database."""
    servings=food.get('servings',{}).get('serving',[])
    if isinstance(servings,dict): servings=[servings]
    if not servings: return None
    def amount(s):
        try: return float(s.get('metric_serving_amount',0))
        except (ValueError,TypeError): return 0
    valid=[s for s in servings if s.get('calories') is not None]
    if not valid: return None
    chosen=min(valid,key=lambda s:abs(amount(s)-target_grams)) if target_grams and any(amount(s)>0 for s in valid) else valid[0]
    return {'serving_id':str(chosen.get('serving_id','')) or None,
            'serving_description':str(chosen.get('serving_description','')),
            'calories':chosen.get('calories'), 'protein':chosen.get('protein'),
            'carbohydrate':chosen.get('carbohydrate'), 'fat':chosen.get('fat'),
            'metric_serving_amount':chosen.get('metric_serving_amount'),
            'metric_serving_unit':chosen.get('metric_serving_unit')}


def scale_serving_to_grams(preview, estimated_grams):
    """Transient Python calculation for a comparable gram-based FatSecret serving.
    No FatSecret-derived numeric values should be stored in SQLite.
    """
    if not preview or preview.get('metric_serving_unit')!='g': return None
    try:
        mass=float(preview['metric_serving_amount'])
        if mass<=0 or estimated_grams<=0: return None
        ratio=float(estimated_grams)/mass
        return {k:round(float(preview[k])*ratio,1) for k in ('calories','protein','fat','carbohydrate')}
    except (KeyError,ValueError,TypeError): return None
