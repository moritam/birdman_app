import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.judge import JUDGE_VERSION, ClaudeJudge, FakeJudge, JudgeError, default_judge, resolve_model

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
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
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


def test_haiku_is_selectable_and_skips_server_fallback():
    evaluation = FakeJudge().evaluate(PNG, "image/png")
    client = StubClient(response(text=json.dumps(evaluation, ensure_ascii=False)))

    judge = ClaudeJudge(client, model="haiku")
    assert judge.evaluate(PNG, "image/png") == evaluation

    call = client.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    # Haiku 5.5 はサーバー側のフォールバックに対応していないので送らない
    assert "fallbacks" not in call and "betas" not in call
    assert call["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.parametrize("name,model", [
    (None, "claude-opus-5-5"), ("", "claude-opus-5-5"), ("Haiku", "claude-haiku-5-5"),
    (" sonnet ", "claude-sonnet-5-5"), ("claude-haiku-5-5", "claude-haiku-5-5"),
])
def test_resolve_model(name, model):
    assert resolve_model(name) == model


def test_unknown_model_is_rejected_at_startup(monkeypatch):
    monkeypatch.delenv("BIRDMAN_FAKE_JUDGE", raising=False)
    monkeypatch.setenv("BIRDMAN_JUDGE_MODEL", "gpt")
    with pytest.raises(ValueError, match="haiku"):
        default_judge()


def test_judge_version_differs_by_model():
    # モデルを切り替えたら、別モデルの審査結果を使い回さない
    opus = ClaudeJudge(StubClient(), model="opus").version
    haiku = ClaudeJudge(StubClient(), model="haiku").version
    assert opus != haiku and opus.startswith(JUDGE_VERSION)


def test_fake_judge_speaks_english_when_locale_is_en():
    ja = FakeJudge().evaluate(PNG, "image/png")
    en = FakeJudge().evaluate(PNG, "image/png", "en")
    assert "デモ審査" in ja["judge_comment"]
    assert "demo" in en["judge_comment"].lower()
    assert en["design_name"].startswith("Test Aircraft")
    # 採点そのものは言語で変わらない
    assert en["scores"] == ja["scores"] and en["aircraft_type"] == ja["aircraft_type"]


def test_claude_judge_uses_english_prompt_and_schema_for_en():
    evaluation = FakeJudge().evaluate(PNG, "image/png", "en")
    client = StubClient(response(text=json.dumps(evaluation, ensure_ascii=False)))

    assert ClaudeJudge(client).evaluate(PNG, "image/png", "en") == evaluation

    call = client.calls[0]
    assert "human-powered aircraft contest" in call["system"]
    schema = call["output_config"]["format"]["schema"]
    assert "English" in schema["properties"]["design_name"]["description"]
    assert call["messages"][0]["content"][1]["text"] == "Please judge this aircraft design."
