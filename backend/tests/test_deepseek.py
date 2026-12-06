from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import BaseModel, ValidationError

from smartflight.services import llm


class Intent(BaseModel):
    is_flight_related: bool


def test_deepseek_json(monkeypatch):
    monkeypatch.setattr(llm.settings, "DEEPSEEK_API_KEY", "dummy")
    factory = Mock()
    client = llm.client_for(factory)
    factory.assert_called_once_with(api_key="dummy", base_url="https://api.deepseek.com")
    message = SimpleNamespace(content='{"is_flight_related":true}')
    create = client.chat.completions.create
    create.return_value.choices = [SimpleNamespace(message=message)]
    args = dict(model="unused", messages=[], response_format=Intent)
    assert llm.extract(client, **args).is_flight_related
    assert create.call_args.kwargs["model"] == llm.settings.DEEPSEEK_MODEL
    assert create.call_args.kwargs["response_format"] == {"type": "json_object"}
    message.content = "{}"
    with pytest.raises(ValidationError):
        llm.extract(client, **args)
