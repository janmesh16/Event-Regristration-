import json
import time
import httpx
from app.utils.errors import AIServiceUnavailableError, RateLimitExceededError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def _extract_json_text(raw_text: str) -> str:
    cleaned = (raw_text or '').strip()
    if cleaned.startswith('```'):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith('```'):
            lines = lines[1:]
        if lines and lines[-1].strip() == '```':
            lines = lines[:-1]
        cleaned = '\n'.join(lines).strip()
    return cleaned


def _call_gemini_api(*, api_key: str, model: str, base_url: str, system_prompt: str, user_prompt: str, timeout: float, temperature: float) -> str:
    root = base_url.rstrip('/') if base_url else 'https://generativelanguage.googleapis.com/v1beta'
    url = f'{root}/models/{model}:generateContent'
    payload = {
        'system_instruction': {'parts': [{'text': system_prompt}]},
        'contents': [{'role': 'user', 'parts': [{'text': user_prompt}]}],
        'generationConfig': {
            'temperature': temperature,
            'responseMimeType': 'application/json',
        },
    }
    headers = {
        'Content-Type': 'application/json',
        'x-goog-api-key': api_key,
    }
    response = httpx.post(url, json=payload, headers=headers, timeout=timeout)
    if response.status_code == 429:
        raise RateLimitExceededError('AI provider rate limit reached. Please retry shortly.')
    if response.status_code >= 400:
        logger.warning('Gemini API returned HTTP status=%s', response.status_code)
        raise AIServiceUnavailableError()

    data = response.json()
    candidates = data.get('candidates') or []
    if not candidates:
        raise AIServiceUnavailableError()
    parts = (candidates[0].get('content') or {}).get('parts') or []
    if not parts or 'text' not in parts[0]:
        raise AIServiceUnavailableError()
    return parts[0]['text']


def _call_openai_api(*, api_key: str, model: str, base_url: str, system_prompt: str, user_prompt: str, timeout: float, temperature: float) -> str:
    root = base_url.rstrip('/') if base_url else 'https://api.openai.com/v1'
    url = f'{root}/chat/completions'
    payload = {
        'model': model,
        'temperature': temperature,
        'response_format': {'type': 'json_object'},
        'messages': [
            {'role': 'system', 'content': system_prompt},
            {'role': 'user', 'content': user_prompt},
        ],
    }
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}',
    }
    response = httpx.post(url, json=payload, headers=headers, timeout=timeout)
    if response.status_code == 429:
        raise RateLimitExceededError('AI provider rate limit reached. Please retry shortly.')
    if response.status_code >= 400:
        logger.warning('OpenAI-compatible API returned HTTP status=%s', response.status_code)
        raise AIServiceUnavailableError()

    data = response.json()
    choices = data.get('choices') or []
    if not choices:
        raise AIServiceUnavailableError()
    content = (choices[0].get('message') or {}).get('content')
    if not content:
        raise AIServiceUnavailableError()
    return content


def generate_structured_json(
    ai_params: dict,
    *,
    system_prompt: str,
    user_prompt: str,
) -> dict | None:
    """
    Invoke the configured LLM provider via HTTPS with strict timeout and retries.
    Returns parsed JSON dict, or None if the model produced malformed JSON.
    Raises AIServiceUnavailableError when unconfigured/timed out/unavailable, or
    RateLimitExceededError when upstream throttles after retries.
    """
    api_key = (ai_params.get('api_key') or '').strip()
    provider = (ai_params.get('provider') or 'gemini').strip().lower()
    model = (ai_params.get('model') or 'gemini-2.5-flash').strip()
    base_url = (ai_params.get('base_url') or '').strip()
    timeout = float(ai_params.get('timeout_seconds', 15.0))
    temperature = float(ai_params.get('temperature', 0.0))
    max_retries = max(0, int(ai_params.get('max_retries', 1)))

    if not api_key:
        logger.warning('AI provider key missing for provider=%s', provider)
        raise AIServiceUnavailableError(
            'The AI FAQ assistant is not configured yet. Please contact the event coordinator.'
        )

    caller = _call_gemini_api if provider == 'gemini' else _call_openai_api if provider == 'openai' else None
    if caller is None:
        logger.error('Unsupported AI provider configured: %s', provider)
        raise AIServiceUnavailableError()

    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            raw_text = caller(
                api_key=api_key,
                model=model,
                base_url=base_url,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                timeout=timeout,
                temperature=temperature,
            )
            cleaned = _extract_json_text(raw_text)
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            logger.warning('LLM returned malformed JSON output')
            return None
        except RateLimitExceededError as exc:
            last_error = exc
            if attempt < max_retries:
                time.sleep(0.35 * (attempt + 1))
                continue
            raise
        except httpx.TimeoutException as exc:
            last_error = exc
            logger.warning('LLM provider timeout attempt=%s provider=%s', attempt + 1, provider)
            if attempt < max_retries:
                continue
            raise AIServiceUnavailableError(
                'The AI assistant took too long to respond. Please try again shortly.'
            ) from exc
        except httpx.RequestError as exc:
            last_error = exc
            logger.warning('LLM provider network error provider=%s type=%s', provider, type(exc).__name__)
            if attempt < max_retries:
                continue
            raise AIServiceUnavailableError() from exc

    if isinstance(last_error, RateLimitExceededError):
        raise last_error
    raise AIServiceUnavailableError()
