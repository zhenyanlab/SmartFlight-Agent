"""Provider selection and validated structured output for flight agents."""
import json

from smartflight.config import settings


def client_for(factory):
    if settings.DEEPSEEK_API_KEY:
        return factory(api_key=settings.DEEPSEEK_API_KEY, base_url="https://api.deepseek.com", timeout=35)
    return factory(api_key=settings.openai_api_key).with_options(timeout=35) if settings.openai_enabled else None


def model_for(default):
    return settings.DEEPSEEK_MODEL if settings.DEEPSEEK_API_KEY else default


from . import trace


def extract(client, *, model, messages, response_format, app_messages=False, thinking=False):
    if app_messages:
        from openai import APIConnectionError
        from . import live_retry
        # Retry only this model request. Disable SDK retries to avoid multiplying attempts.
        client = client.with_options(max_retries=0)
        return live_retry.lookup(response_format.__name__,
            lambda: _extract_once(client, model, messages, response_format, app_messages, thinking),
            retryable=lambda exc: isinstance(exc, APIConnectionError) or
                getattr(exc, "status_code", None) in (408, 425, 429, 500, 502, 503, 504))
    return _extract_once(client, model, messages, response_format, app_messages, thinking)


def _extract_once(client, model, messages, response_format, app_messages, thinking=False):
    deepseek = bool(settings.DEEPSEEK_API_KEY)
    model = model_for(model)
    schema = response_format.model_json_schema()
    if deepseek:
        instruction = "Return one JSON object matching this JSON Schema. Output JSON only.\n" + json.dumps(schema, ensure_ascii=False)
        messages = [{"role":"system","content":instruction}, *messages]
    args = trace.model_args(model, messages, schema, app_messages=app_messages)
    args["provider"] = "DeepSeek" if deepseek else "OpenAI"
    args["endpoint"] = "chat.completions"
    if deepseek:
        args["extra_body"] = {"thinking":{"type":"enabled" if thinking else "disabled"}}
    args["response_format"] = "json_object" if deepseek else "structured parse"
    with trace.call("LLM", response_format.__name__, args) as out:
        if deepseek:
            result = client.chat.completions.create(
                model=model, messages=messages, response_format={"type":"json_object"}, temperature=0,
                extra_body=args["extra_body"], **({'reasoning_effort':'low'} if thinking else {}))
            trace.model_result(out,result)
            parsed = response_format.model_validate_json(result.choices[0].message.content or "")
        else:
            result = client.beta.chat.completions.parse(
                model=model, messages=messages, response_format=response_format)
            trace.model_result(out,result)
            parsed = result.choices[0].message.parsed
        # Keep the provider's actual business fields, without injecting schema defaults.
        raw = getattr(result.choices[0].message, "content", None)
        if isinstance(raw, str) and raw:
            try:
                fields = json.loads(raw)
            except ValueError:
                fields = None
            if isinstance(fields, dict):
                out["content"] = {k:v for k,v in fields.items() if k in response_format.model_fields}
        if "content" not in out:
            out["content"] = parsed
            out["format"] = "SDK parsed"

        out["validated"] = parsed
        return parsed


def completion(client, *, model, messages):
    with trace.call("LLM","recommendation",trace.model_args(model,messages,app_messages=True)) as out:
        result=client.chat.completions.create(model=model,messages=messages)
        trace.model_result(out,result)
        out["content"]=result.choices[0].message.content
        return result
