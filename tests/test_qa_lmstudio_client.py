# -*- coding: utf-8 -*-
"""QA: клиент LM Studio без сети (F-10, E-03)."""
from __future__ import annotations

import base64
import io
import json
from unittest.mock import patch

import pytest
import requests
from PIL import Image

from lmstudio_client import LMStudio, LMStudioError, LMStudioUnavailable, _BadRequest, image_to_data_url


class Resp:
    def __init__(self, data=None, status=200, text=None, bad_json=False):
        self._data, self.status_code, self.bad_json = data, status, bad_json
        self.text = text if text is not None else json.dumps(data)

    def json(self):
        if self.bad_json:
            raise ValueError("not json")
        return self._data


def chat(content, **extra):
    msg = {"content": content}
    msg.update(extra.pop("message", {}))
    return {"choices": [{"message": msg, "finish_reason": extra.pop("finish_reason", "stop")}], **extra}


class Net:
    """Подставляет requests.request: очередь ответов (или исключений) и журнал вызовов."""

    def __init__(self, *items):
        self.items, self.calls = list(items), []

    def __call__(self, method, url, json=None, timeout=None):
        self.calls.append({"method": method, "url": url, "json": json, "timeout": timeout})
        item = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep():
    with patch("lmstudio_client.time.sleep") as s:
        yield s


def run(net, fn):
    with patch("lmstudio_client.requests.request", net):
        return fn()


# --------------------------------------------------------------------------- E-03: низкий уровень
def test_connection_refused_is_reported_as_unavailable_with_hint():
    net = Net(requests.exceptions.ConnectionError("refused"))
    with pytest.raises(LMStudioUnavailable, match="Start Server"):
        run(net, lambda: LMStudio("http://h:1/v1").list_models())
    assert len(net.calls) == 1                                    # без бессмысленных повторов


def test_connect_timeout_counts_as_unavailable_but_read_timeout_does_not():
    with pytest.raises(LMStudioUnavailable):
        run(Net(requests.exceptions.ConnectTimeout("t")), lambda: LMStudio().list_models())
    with pytest.raises(LMStudioError) as e:
        run(Net(requests.exceptions.ReadTimeout("t")), lambda: LMStudio().list_models())
    assert not isinstance(e.value, LMStudioUnavailable) and "Таймаут" in str(e.value)


def test_http_5xx_is_retried_once_then_succeeds(no_sleep):
    net = Net(Resp(status=503, text="busy"), Resp({"data": [{"id": "m1"}]}))
    assert run(net, lambda: LMStudio().list_models()) == ["m1"]
    assert len(net.calls) == 2 and no_sleep.called


def test_http_5xx_twice_raises_with_status_and_body_excerpt():
    net = Net(Resp(status=500, text="boom " * 100))
    with pytest.raises(LMStudioError, match="HTTP 500: boom"):
        run(net, lambda: LMStudio().list_models())
    assert len(net.calls) == 2


@pytest.mark.parametrize("status", [401, 403, 404, 429])
def test_http_4xx_is_not_retried(status):
    net = Net(Resp(status=status, text="nope"))
    with pytest.raises(LMStudioError, match=f"HTTP {status}"):
        run(net, lambda: LMStudio().list_models())
    assert len(net.calls) == 1


def test_http_400_raises_internal_bad_request():
    with pytest.raises(_BadRequest):
        run(Net(Resp(status=400, text="bad")), lambda: LMStudio()._request("GET", "/x"))


def test_non_json_success_response_is_an_error():
    with pytest.raises(LMStudioError, match="не JSON"):
        run(Net(Resp(bad_json=True)), lambda: LMStudio().list_models())


def test_url_building_trailing_slash_and_root_api():
    net = Net(Resp({"data": []}))
    run(net, lambda: LMStudio("http://h:1234/v1/").list_models())
    run(net, lambda: LMStudio("http://h:1234/v1/")._request("GET", "/api/v0/models", root=True))
    assert [c["url"] for c in net.calls] == ["http://h:1234/v1/models", "http://h:1234/api/v0/models"]


def test_timeout_is_passed_to_requests():
    net = Net(Resp({"data": []}))
    run(net, lambda: LMStudio(timeout=7).list_models())
    assert net.calls[0]["timeout"] == 7


# --------------------------------------------------------------------------- модели
def test_detailed_models_returns_empty_list_on_old_lm_studio_but_raises_if_unreachable():
    assert run(Net(Resp(status=404, text="x")), lambda: LMStudio()._detailed_models()) == []
    with pytest.raises(LMStudioUnavailable):
        run(Net(requests.exceptions.ConnectionError("x")), lambda: LMStudio()._detailed_models())
    assert run(Net(Resp([1, 2])), lambda: LMStudio()._detailed_models()) == []
    assert run(Net(Resp({"data": [1, {"x": 1}, {"id": "ok"}]})), lambda: LMStudio()._detailed_models()) == [{"id": "ok"}]


def test_ensure_model_respects_explicit_model_and_records_its_type():
    net = Net(Resp({"data": [{"id": "a", "type": "llm", "state": "loaded"}]}))
    c = LMStudio(model="a")
    assert run(net, c.ensure_model) == "a" and c.model_type == "llm"
    with pytest.raises(LMStudioError, match="не понимает картинки"):
        c.require_vision()
    c2 = LMStudio(model="unknown-model")
    run(net, c2.ensure_model)
    assert c2.model_type is None
    c2.require_vision()


def test_ensure_model_prefers_loaded_vision_model():
    net = Net(Resp({"data": [
        {"id": "text-only", "type": "llm", "state": "loaded"},
        {"id": "vlm-unloaded", "type": "vlm", "state": "not-loaded"},
        {"id": "vlm-loaded", "type": "vlm", "state": "loaded"}]}))
    c = LMStudio()
    assert run(net, c.ensure_model) == "vlm-loaded" and c.model_type == "vlm"


def test_ensure_model_falls_back_to_first_non_embedding_model_from_v1_models():
    net = Net(Resp(status=404, text="no v0"), Resp({"data": [{"id": "text-embedding-nomic"}, {"id": "gemma"}]}))
    c = LMStudio()
    assert run(net, c.ensure_model) == "gemma"


def test_ensure_model_with_nothing_loaded_explains_what_to_do():
    net = Net(Resp({"data": []}))
    with pytest.raises(LMStudioError, match="vision-модель"):
        run(net, LMStudio().ensure_model)
    net = Net(Resp(status=404, text=""), Resp({"data": [{"id": "only-embeddings"}, {"id": "EMBED-2"}]}))
    with pytest.raises(LMStudioError):
        run(net, LMStudio().ensure_model)


@pytest.mark.parametrize("entry,expected", [({"loaded_context_length": 4096}, 4096), ({"max_context_length": 8192}, 8192), ({}, None)])
def test_context_length(entry, expected):
    net = Net(Resp({"data": [{"id": "m", **entry}]}))
    assert run(net, LMStudio(model="m").context_length) == expected


def test_context_length_is_none_when_server_unreachable_or_model_missing():
    assert run(Net(Resp({"data": [{"id": "other"}]})), LMStudio(model="m").context_length) is None
    assert run(Net(Resp({"data": [{"id": "m", "loaded_context_length": "abc"}]})), LMStudio(model="m").context_length) is None


# --------------------------------------------------------------------------- _parse_json
@pytest.mark.parametrize("content,expected", [
    ('{"a": 1}', {"a": 1}),
    ('```json\n{"a": 1}\n```', {"a": 1}),
    ('```\n{"a": 1}\n```', {"a": 1}),
    ('<think>размышляю {"x": 2}</think>{"a": 1}', {"a": 1}),
    ('Вот ответ:\n{"a": {"b": [1, 2]}}\nГотово!', {"a": {"b": [1, 2]}}),
    ('{"текст": "нос 🎨 人体"}', {"текст": "нос 🎨 人体"}),
])
def test_parse_json_accepts_common_model_output_shapes(content, expected):
    assert LMStudio._parse_json(chat(content)) == expected


def test_parse_json_falls_back_to_reasoning_content():
    assert LMStudio._parse_json(chat("", message={"reasoning_content": '{"a": 5}'})) == {"a": 5}
    assert LMStudio._parse_json(chat("   ", message={"reasoning_content": '<think>x</think>{"a": 6}'})) == {"a": 6}


@pytest.mark.parametrize("content", ["", "just words", "[1, 2, 3]", "{broken", '"string"', "123", "<think>{}</think>"])
def test_parse_json_rejects_non_object_output_with_clear_error(content):
    with pytest.raises(LMStudioError):
        LMStudio._parse_json(chat(content))


@pytest.mark.parametrize("data", [{}, {"choices": []}, {"choices": [{}]}, None, [], {"choices": None}, {"choices": [{"message": None}]}])
def test_parse_json_rejects_unexpected_response_structure(data):
    with pytest.raises(LMStudioError):
        LMStudio._parse_json(data)


def test_parse_json_error_message_contains_text_excerpt_without_newlines():
    with pytest.raises(LMStudioError) as e:
        LMStudio._parse_json(chat("line1\nline2 " + "x" * 500))
    assert "\n" not in str(e.value) and len(str(e.value)) < 400


# --------------------------------------------------------------------------- chat_json / структурированный вывод
SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}}


def test_chat_json_sends_schema_image_and_collects_usage_meta():
    net = Net(Resp({**chat('{"a": 1}'), "usage": {"prompt_tokens": 11, "completion_tokens": 5}}))
    c = LMStudio(model="m")
    res, meta = run(net, lambda: c.chat_json_ex("sys", "user", Image.new("RGB", (10, 10)), SCHEMA, 123))
    assert res == {"a": 1} and meta["prompt_tokens"] == 11 and meta["completion_tokens"] == 5 and meta["retries"] == 0
    body = net.calls[0]["json"]
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA and body["max_tokens"] == 123 and body["model"] == "m"
    parts = body["messages"][1]["content"]
    assert parts[0] == {"type": "text", "text": "user"} and parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_server_rejecting_json_schema_switches_to_prompt_hint_and_remembers():
    net = Net(Resp(status=400, text="response_format unsupported"), Resp(chat('{"a": 2}')), Resp(chat('{"a": 3}')))
    c = LMStudio(model="m")
    assert run(net, lambda: c.chat_json("sys", "user", schema=SCHEMA)) == {"a": 2}
    assert c.use_schema is False
    assert "response_format" not in net.calls[1]["json"] and "строго по этой схеме" in net.calls[1]["json"]["messages"][0]["content"]
    run(net, lambda: c.chat_json("sys", "user", schema=SCHEMA))
    assert len(net.calls) == 3 and "response_format" not in net.calls[2]["json"]       # больше не пробует схему


def test_bad_request_even_without_schema_becomes_readable_error():
    with pytest.raises(LMStudioError, match="Сервер отклонил запрос"):
        run(Net(Resp(status=400, text="context too long")), lambda: LMStudio(model="m").chat_json("s", "u"))


def test_invalid_json_triggers_second_attempt_with_higher_temperature_and_reports_retry():
    net = Net(Resp(chat("not json at all")), Resp(chat('{"a": 9}')))
    res, meta = run(net, lambda: LMStudio(model="m").chat_json_ex("s", "u"))
    assert res == {"a": 9} and meta["retries"] == 1
    assert [c["json"]["temperature"] for c in net.calls] == [0.1, 0.4]


def test_two_invalid_answers_raise_the_parse_error_after_exactly_two_requests():
    net = Net(Resp(chat("garbage")))
    with pytest.raises(LMStudioError, match="Не удалось разобрать JSON"):
        run(net, lambda: LMStudio(model="m").chat_json("s", "u"))
    assert len(net.calls) == 2


def test_extra_parameters_are_dropped_when_server_does_not_accept_them():
    net = Net(Resp(status=500, text="x"), Resp(status=500, text="x"), Resp(chat('{"a": 1}')))
    with patch("lmstudio_client.requests.request", net):
        res, _ = LMStudio(model="m").chat_json_ex("s", "u", extra={"repeat_penalty": 1.2})
    assert res == {"a": 1}
    assert "repeat_penalty" in net.calls[0]["json"] and "repeat_penalty" not in net.calls[-1]["json"]


def test_extra_parameters_do_not_mask_unavailable_server():
    net = Net(requests.exceptions.ConnectionError("down"))
    with pytest.raises(LMStudioUnavailable):
        run(net, lambda: LMStudio(model="m").chat_json_ex("s", "u", extra={"x": 1}))


def test_schema_hint_does_not_mutate_original_messages():
    msgs = [{"role": "system", "content": "orig"}, {"role": "user", "content": "u"}]
    out = LMStudio._with_schema_hint(msgs, SCHEMA)
    assert msgs[0]["content"] == "orig" and out[0]["content"].startswith("orig") and "schema" in out[0]["content"] or "схеме" in out[0]["content"]


def test_usage_with_missing_or_null_tokens_is_tolerated():
    net = Net(Resp({**chat('{"a": 1}'), "usage": {"prompt_tokens": None}}))
    _, meta = run(net, lambda: LMStudio(model="m").chat_json_ex("s", "u"))
    assert meta["prompt_tokens"] == 0 and meta["completion_tokens"] == 0


# --------------------------------------------------------------------------- chat_text
def test_chat_text_strips_think_blocks_and_reports_truncation():
    net = Net(Resp(chat("<think>hidden\nreasoning</think>Привет", finish_reason="length")))
    text, meta = run(net, lambda: LMStudio(model="m").chat_text("s", "u"))
    assert text == "Привет" and meta["truncated"] is True


def test_chat_text_retries_without_extra_params_after_bad_request():
    net = Net(Resp(status=400, text="unknown param"), Resp(chat("ok")))
    text, _ = run(net, lambda: LMStudio(model="m").chat_text("s", "u", extra={"frequency_penalty": 0.5}))
    assert text == "ok" and "frequency_penalty" in net.calls[0]["json"] and "frequency_penalty" not in net.calls[1]["json"]


@pytest.mark.parametrize("data", [{}, {"choices": []}, {"choices": [{"message": None}]}])
def test_chat_text_rejects_malformed_responses(data):
    with pytest.raises(LMStudioError):
        run(Net(Resp(data)), lambda: LMStudio(model="m").chat_text("s", "u"))


def test_chat_text_with_empty_content_returns_empty_string():
    text, _ = run(Net(Resp(chat(None))), lambda: LMStudio(model="m").chat_text("s", "u"))
    assert text == ""


# --------------------------------------------------------------------------- embeddings
def test_embed_requires_model_and_returns_vectors_in_input_order():
    with pytest.raises(LMStudioError, match="embedding-модель"):
        LMStudio().embed(["a"])
    net = Net(Resp({"data": [{"index": 1, "embedding": [2.0]}, {"index": 0, "embedding": [1.0]}]}))
    assert run(net, lambda: LMStudio(embed_model="e").embed(["a", "b"])) == [[1.0], [2.0]]


def test_embed_detects_vector_count_mismatch_and_bad_request():
    with pytest.raises(LMStudioError, match="Число векторов"):
        run(Net(Resp({"data": [{"index": 0, "embedding": [1.0]}]})), lambda: LMStudio(embed_model="e").embed(["a", "b"]))
    with pytest.raises(LMStudioError, match="отклонён"):
        run(Net(Resp(status=400, text="x")), lambda: LMStudio(embed_model="e").embed(["a"]))


# --------------------------------------------------------------------------- картинки
@pytest.mark.parametrize("size,max_side,expected_max", [((2000, 1000), 768, 768), ((100, 3000), 768, 768), ((50, 50), 768, 50), ((768, 768), 768, 768)])
def test_image_to_data_url_downscales_preserving_aspect_ratio(size, max_side, expected_max):
    url = image_to_data_url(Image.new("RGB", size), max_side)
    im = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert max(im.size) == expected_max
    assert abs(im.width / im.height - size[0] / size[1]) < 0.05 * max(1, size[0] / size[1]) + 0.05


@pytest.mark.parametrize("mode", ["RGBA", "L", "P", "LA", "CMYK"])
def test_image_to_data_url_accepts_any_mode(mode):
    assert image_to_data_url(Image.new("RGB", (30, 30), "red").convert(mode)).startswith("data:image/jpeg;base64,")


# --------------------------------------------------------------------------- SEC-08: секреты
@pytest.mark.parametrize("url,shown", [
    ("http://user:s3cret@lm.test:1234/v1", "http://***@lm.test:1234/v1"), ("https://token@host/v1", "https://***@host/v1"),
    ("http://user:p@ss@h:1/v1", "http://***@h:1/v1"), ("http://lm.test:1234/v1", "http://lm.test:1234/v1"),
])
def test_credentials_in_server_url_never_appear_in_error_messages(url, shown):
    with pytest.raises(LMStudioUnavailable) as e:
        run(Net(requests.exceptions.ConnectionError("refused")), lambda: LMStudio(url).list_models())
    assert shown in str(e.value) and "s3cret" not in str(e.value) and "p@ss" not in str(e.value) and "token@" not in str(e.value)


def test_api_lm_error_detail_does_not_contain_credentials(server):
    with patch("lmstudio_client.requests.request", side_effect=requests.exceptions.ConnectionError("refused")):
        status, d = server.json("GET", "/api/lm?url=http%3A%2F%2Fuser%3As3cret%40lm.test%3A1234%2Fv1")
    assert status == 200 and d["ok"] is False and "s3cret" not in d["error_detail"] and "***@lm.test" in d["error_detail"]
