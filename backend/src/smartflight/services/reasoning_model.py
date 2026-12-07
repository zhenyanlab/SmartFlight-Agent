"""Preserve provider protocol fields without interpreting or displaying their contents."""
from langchain_deepseek import ChatDeepSeek


class TravelChatDeepSeek(ChatDeepSeek):
    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        messages = self._convert_input(input_).to_messages()
        for original, outgoing in zip(messages, payload['messages'], strict=True):
            if original.type == 'ai' and 'reasoning_content' in original.additional_kwargs:
                outgoing['reasoning_content'] = original.additional_kwargs['reasoning_content']
        return payload
