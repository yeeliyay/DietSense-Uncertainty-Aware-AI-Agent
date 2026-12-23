"""Google Gemini API adapter; JSON structured output and plain-text responses.

No Gemini response payloads or API keys are persisted by this module.
"""
import json
import os
import re
import random
import time

DEFAULT_MODEL = 'gemini-3.8-flash'


def normalize_model_id(value):
    """Accept Gemini model IDs, not display names or .env assignment strings.

    google-genai accepts a bare model ID; normalize the optional models/ prefix
    so UI copy/paste cannot accidentally produce models/models/... paths.
    """
    raw = str(value or '').strip().strip('\"\'').strip()
    while raw.startswith('models/'):
        raw = raw[len('models/'): ]
    if not re.fullmatch(r'gemini-[A-Za-z0-9][A-Za-z0-9._-]*', raw):
        raise ValueError(
            'Gemini 模型 ID 格式錯誤。請在「Gemini 模型 ID」欄位輸入 '
            'gemini-3.8-flash（不要輸入 Gemini 2.5 Flash、GEMINI_MODEL= 或整段網址）。'
        )
    return raw


def _generate(instructions, user_text, model=None, client=None, json_mode=True):
    """Generate while the Gemini HTTP client is guaranteed to remain open.

    A client supplied by the caller is owned by the caller and is never closed here.
    Otherwise create a new short-lived client with an explicit context manager.
    Do not chain `genai.Client(...).models.generate_content(...)`: a temporary
    Client can be finalized and close its HTTP transport before the request ends.
    """
    if not isinstance(user_text, str) or not user_text.strip():
        raise ValueError('Gemini 輸入文字不可為空')
    cfg = {
        'system_instruction': instructions,
        'response_mime_type': 'application/json' if json_mode else 'text/plain',
        'temperature': 0.2,
    }
    selected_model = normalize_model_id(model or os.getenv('GEMINI_MODEL', DEFAULT_MODEL))

    def is_temporary_overload(exc):
        """Retry only temporary 503 UNAVAILABLE responses, not 400/401/429."""
        code = getattr(exc, 'code', None)
        if callable(code):
            try:
                code = code()
            except Exception:
                code = None
        status = getattr(exc, 'status', None)
        message = str(exc)
        return (str(code) == '503' or str(status).upper() == 'UNAVAILABLE'
                or bool(re.search(r'\b503\b', message))
                or ('UNAVAILABLE' in message.upper() and 'high demand' in message.lower()))

    # At most two automatic retries by default; keep the requested model unchanged.
    # Env overrides are optional and bounded to prevent excessive requests.
    try:
        retries = max(0, min(5, int(os.getenv('GEMINI_503_RETRIES', '2'))))
    except (ValueError, TypeError):
        retries = 2
    try:
        base_delay = max(0.0, min(30.0, float(os.getenv('GEMINI_503_BASE_DELAY', '2'))))
    except (ValueError, TypeError):
        base_delay = 2.0

    def send(active_client):
        for attempt in range(retries + 1):
            try:
                return active_client.models.generate_content(
                    model=selected_model,
                    contents=user_text,
                    config=cfg,
                )
            except Exception as exc:
                if not is_temporary_overload(exc):
                    raise
                if attempt >= retries:
                    raise RuntimeError(
                        f'Gemini 服務目前繁忙（503 UNAVAILABLE），已自動重試 {retries} 次仍未成功。'
                        '請稍後再試；已儲存的飲食與運動紀錄不受影響，'
                        '可先查看本機詳細營養報告。'
                    ) from exc
                # Exponential backoff with small jitter, capped to 30 seconds.
                delay = min(30.0, base_delay * (2 ** attempt))
                time.sleep(delay * (0.85 + random.random() * 0.3))

    try:
        if client is not None:
            response = send(client)
        else:
            key = os.getenv('GEMINI_API_KEY', '').strip()
            if not key:
                raise RuntimeError('找不到 GEMINI_API_KEY，請在 .env 設定 Google AI Studio API Key')
            from google import genai
            # Keep client alive throughout all retries, then close deterministically.
            with genai.Client(api_key=key) as active_client:
                response = send(active_client)
    except Exception as exc:
        message = str(exc)
        if '429' in message or 'RESOURCE_EXHAUSTED' in message or 'quota' in message.lower():
            raise RuntimeError('Gemini API 配額或速率限制已達上限，請到 Google AI Studio 查看用量並稍後再試。未儲存資料。') from exc
        if 'client has been closed' in message.lower():
            raise RuntimeError('Gemini 連線用戶端已關閉。請重新啟動 Streamlit。未儲存資料。') from exc
        if 'unexpected model name format' in message.lower():
            raise ValueError(
                f'Gemini API 不接受模型名稱 {selected_model!r}。請將介面中的「Gemini 模型 ID」改成 '
                'gemini-3.8-flash，並確認 .env 的 GEMINI_MODEL 設定。未儲存資料。'
            ) from exc
        raise
    content = getattr(response, 'text', None)
    if not content or not content.strip():
        raise ValueError('Gemini 沒有回傳內容，未儲存資料')
    return content.strip()


def response_json(instructions, user_text, model=None, client=None):
    """Return a validated JSON object from Gemini native JSON MIME mode."""
    content = _generate(instructions, user_text, model, client, json_mode=True)
    try:
        result = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError('Gemini 回傳的 JSON 格式錯誤，未儲存資料') from exc
    if not isinstance(result, dict):
        raise ValueError('Gemini 必須回傳 JSON 物件，未儲存資料')
    return result


def response_text(instructions, user_text, model=None, client=None):
    return _generate(instructions, user_text, model, client, json_mode=False)
