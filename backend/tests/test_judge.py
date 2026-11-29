import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.judge import MODEL, ClaudeJudge, FakeJudge, JudgeError

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


class StubClient:
    """client.beta.messages.create の呼び出しを記録し、決めた応答を返す。"""

    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def response(stop_reason="end_turn", text=None):
    content = [SimpleNamespace(type="text", text=text)] if text is not None else []
    return SimpleNamespace(stop_reason=stop_reason, content=content)


def api_error(cls, status, message="error"):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx.Response(status, request=req), body=None)


def test_returns_parsed_evaluation_and_sends_image():
    evaluation = FakeJudge().evaluate(PNG, "image/png")
    client = StubClient(response(text=json.dumps(evaluation, ensure_ascii=False)))

    assert ClaudeJudge(client).evaluate(PNG, "image/png") == evaluation

    call = client.calls[0]
    assert call["model"] == MODEL
    assert call["output_config"]["format"]["type"] == "json_schema"
    image = call["messages"][0]["content"][0]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/png"


@pytest.mark.parametrize("stop_reason,text,message", [
    ("refusal", None, "断られました"),
    ("max_tokens", "{", "途中で終わって"),
    ("end_turn", None, "受け取れませんでした"),
    ("end_turn", "not json", "読み取れませんでした"),
    ("end_turn", "[1, 2]", "読み取れませんでした"),
])
def test_unusable_responses_raise_judge_error(stop_reason, text, message):
    with pytest.raises(JudgeError, match=message):
        ClaudeJudge(StubClient(response(stop_reason, text))).evaluate(PNG, "image/png")


@pytest.mark.parametrize("error,message", [
    (api_error(anthropic.AuthenticationError, 401), "現在利用できません"),
    (api_error(anthropic.BadRequestError, 400,
               "Your credit balance is too low to access the Anthropic API."), "現在利用できません"),
    (api_error(anthropic.RateLimitError, 429), "混み合って"),
    (api_error(anthropic.BadRequestError, 400), "審査できませんでした"),
    (api_error(anthropic.InternalServerError, 500), "接続できませんでした"),
])
def test_api_errors_become_judge_errors(error, message, caplog):
    with pytest.raises(JudgeError, match=message):
        ClaudeJudge(StubClient(error=error)).evaluate(PNG, "image/png")
    assert "Claude API error" in caplog.text  # 運営者が原因を追えるようにログに残す
