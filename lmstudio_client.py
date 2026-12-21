# -*- coding: utf-8 -*-
"""Минимальный клиент LM Studio (OpenAI-совместимый сервер, по умолчанию http://localhost:1234/v1).

Что умеет:
  * chat_json — запрос к vision-модели (текст + картинка), ответ строго JSON;
    сначала пробует structured output (response_format=json_schema), при отказе
    сервера переключается на «просто попроси JSON в промпте»;
    если модель вернула битый JSON или сервер отдал 5xx — одна повторная попытка;
  * ensure_model — выбирает загруженную vision-модель (через REST API LM Studio /api/v0/models;
    если он недоступен — первая не-embedding модель из /v1/models);
  * embed — векторы через /v1/embeddings (нужна загруженная embedding-модель);
  * устойчив к моделям с «рассуждениями» (ответ может лежать в reasoning_content
    или быть обёрнут в <think>…</think>).
"""
from __future__ import annotations

import base64
import io
import json
import re
import time

import requests
from PIL import Image


def _hide_credentials(url: str) -> str:
    """http://user:pass@host → http://***@host: логин и пароль не должны попадать в журнал задачи и сообщения об ошибках."""
    return re.sub(r"(?<=//)[^/\s]*@", "***@", str(url))


class LMStudioError(RuntimeError):
    pass


class LMStudioUnavailable(LMStudioError):
    """Сервер не отвечает: не запущен Local Server или неверный адрес."""


class _BadRequest(LMStudioError):
    pass


def image_to_data_url(img: Image.Image, max_side: int = 768, quality: int = 85) -> str:
    im = img.convert("RGB")
    w, h = im.size
    k = max(w, h) / max_side
    if k > 1:
        im = im.resize((round(w / k), round(h / k)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class LMStudio:
    def __init__(self, base_url: str = "http://localhost:1234/v1", model: str | None = None,
                 embed_model: str | None = None, timeout: float = 300, image_side: int = 768):
        self.base = base_url.rstrip("/")
        self.model = model
        self.embed_model = embed_model
        self.timeout = timeout
        self.image_side = image_side
        self.use_schema = True
        self.model_type: str | None = None   # 'vlm' / 'llm' / None (неизвестно)

    # ---------- низкий уровень ----------
    def _request(self, method: str, path: str, payload: dict | None = None, root: bool = False) -> dict:
        url = (self.base.rsplit("/v1", 1)[0] if root else self.base) + path
        last_err: Exception | None = None
        for attempt in (1, 2):
            try:
                r = requests.request(method, url, json=payload, timeout=self.timeout)
            except requests.exceptions.ConnectionError as e:
                raise LMStudioUnavailable(
                    f"LM Studio не отвечает по адресу {_hide_credentials(self.base)}. Откройте вкладку Developer и нажмите "
                    f"Start Server, затем загрузите модель.") from e
            except requests.exceptions.Timeout as e:
                raise LMStudioError("Таймаут ответа модели (увеличьте --timeout или возьмите модель поменьше).") from e
            if r.status_code == 400:
                raise _BadRequest(r.text[:400])
            if r.status_code >= 500 and attempt == 1:
                last_err = LMStudioError(f"HTTP {r.status_code}: {r.text[:200]}")
                time.sleep(2)
                continue
            if r.status_code >= 400:
                raise LMStudioError(f"HTTP {r.status_code}: {r.text[:400]}")
            try:
                return r.json()
            except ValueError as e:
                raise LMStudioError("Сервер вернул не JSON.") from e
        raise last_err or LMStudioError("Не удалось получить ответ сервера.")

    # ---------- модели ----------
    def list_models(self) -> list[str]:
        data = self._request("GET", "/models")
        return [m["id"] for m in data.get("data", [])]

    def _detailed_models(self) -> list[dict]:
        """REST API LM Studio (/api/v0/models): тип модели (llm/vlm/embeddings) и состояние (loaded/not-loaded).
        В старых версиях LM Studio его нет — тогда пустой список."""
        try:
            data = self._request("GET", "/api/v0/models", root=True)
        except LMStudioUnavailable:
            raise
        except LMStudioError:
            return []
        items = data.get("data", []) if isinstance(data, dict) else []
        return [m for m in items if isinstance(m, dict) and "id" in m]

    def ensure_model(self) -> str:
        detailed = self._detailed_models()
        types = {m["id"]: m.get("type") for m in detailed}
        if self.model:
            self.model_type = types.get(self.model)
            return self.model
        loaded = [m for m in detailed if m.get("state") == "loaded"]
        for pick in ([m for m in loaded if m.get("type") == "vlm"],
                     [m for m in detailed if m.get("type") == "vlm" and m.get("state") == "loaded"]):
            if pick:
                self.model, self.model_type = pick[0]["id"], "vlm"
                return self.model
        ids = [i for i in self.list_models() if "embed" not in i.lower()]
        if not ids:
            raise LMStudioError("В LM Studio не загружено ни одной чат-модели. Загрузите vision-модель.")
        self.model = ids[0]
        self.model_type = types.get(self.model)
        return self.model

    def context_length(self) -> int | None:
        """Сколько токенов контекста выставлено у загруженной модели в LM Studio (из /api/v0/models), если известно."""
        try:
            for m in self._detailed_models():
                if m.get("id") == self.model:
                    v = m.get("loaded_context_length") or m.get("max_context_length")
                    return int(v) if v else None
        except (LMStudioError, ValueError, TypeError):
            return None
        return None

    def require_vision(self) -> None:
        """Понятная ошибка вместо загадочного 400, если выбрана текстовая модель."""
        if self.model_type == "llm":
            raise LMStudioError(
                f"Модель «{self.model}» не понимает картинки (тип llm). Загрузите vision-модель (VLM) "
                f"или укажите её через --model.")

    # ---------- чат с JSON ----------
    @staticmethod
    def _with_schema_hint(messages: list[dict], schema: dict) -> list[dict]:
        hint = ("\n\nОтветь ТОЛЬКО одним JSON-объектом без пояснений и без markdown, "
                "строго по этой схеме:\n" + json.dumps(schema, ensure_ascii=False))
        out = [dict(m) for m in messages]
        out[0]["content"] = out[0]["content"] + hint
        return out

    @staticmethod
    def _parse_json(data: dict) -> dict:
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as e:
            raise LMStudioError("Неожиданный формат ответа сервера.") from e
        if not isinstance(msg, dict):                         # "message": null — это ответ сервера, а не сбой программы
            raise LMStudioError("Неожиданный формат ответа сервера.")
        text = msg.get("content") or ""
        if not isinstance(text, str):
            text = ""
        if not text.strip():
            text = msg.get("reasoning_content") or ""
            if not isinstance(text, str):
                text = ""
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
        try:
            res = json.loads(text)
            if isinstance(res, dict):
                return res
        except ValueError:
            pass
        a, b = text.find("{"), text.rfind("}")
        if a != -1 and b > a:
            try:
                res = json.loads(text[a:b + 1])
                if isinstance(res, dict):
                    return res
            except ValueError:
                pass
        raise LMStudioError("Не удалось разобрать JSON из ответа модели: " + text[:200].replace("\n", " "))

    def chat_json(self, system: str, user_text: str, image: Image.Image | None = None,
                  schema: dict | None = None, max_tokens: int = 900, image_side: int | None = None) -> dict:
        return self.chat_json_ex(system, user_text, image, schema, max_tokens, image_side)[0]

    def chat_json_ex(self, system: str, user_text: str, image: Image.Image | None = None,
                     schema: dict | None = None, max_tokens: int = 900,
                     image_side: int | None = None, extra: dict | None = None) -> tuple[dict, dict]:
        """Как chat_json, но возвращает ещё и метаданные запроса: секунды и число токенов (если сервер их отдаёт).
        Потокобезопасен: можно вызывать из нескольких потоков."""
        content: list[dict] = [{"type": "text", "text": user_text}]
        if image is not None:
            content.append({"type": "image_url",
                            "image_url": {"url": image_to_data_url(image, image_side or self.image_side)}})
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        last: Exception | None = None
        meta = {"seconds": 0.0, "prompt_tokens": 0, "completion_tokens": 0, "retries": 0}
        for n, temperature in enumerate((0.1, 0.4)):      # второй заход — чуть «встряхнуть» модель
            base = {"model": self.model, "messages": messages, "temperature": temperature,
                    "max_tokens": max_tokens, "stream": False}
            if extra:
                base.update(extra)
            t0 = time.time()
            try:
                data = self._ask(base, messages, schema)
            except LMStudioError:
                if not extra:
                    raise
                for k in extra:         # сервер не принял дополнительные параметры — без них
                    base.pop(k, None)
                data = self._ask(base, messages, schema)
            meta["seconds"] += time.time() - t0
            usage = data.get("usage") or {}
            meta["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
            meta["completion_tokens"] += int(usage.get("completion_tokens") or 0)
            meta["retries"] = n
            try:
                return self._parse_json(data), meta
            except LMStudioError as e:
                last = e
        raise last or LMStudioError("Не удалось получить ответ от модели.")

    def chat_text(self, system: str, user_text: str, image: Image.Image | None = None, max_tokens: int = 1500,
                  image_side: int | None = None, temperature: float = 0.2,
                  extra: dict | None = None) -> tuple[str, dict]:
        """Запрос с ответом обычным текстом (перевод, пересказ). Возвращает (текст, метаданные).
        meta['truncated'] = True, если ответ оборвался по лимиту токенов. Потокобезопасен."""
        content: list[dict] = [{"type": "text", "text": user_text}]
        if image is not None:
            content.append({"type": "image_url",
                            "image_url": {"url": image_to_data_url(image, image_side or self.image_side)}})
        payload = {"model": self.model,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                   "temperature": temperature, "max_tokens": max_tokens, "stream": False}
        t0 = time.time()
        if extra:                       # например {"frequency_penalty": 0.5, "repeat_penalty": 1.15}
            try:
                data = self._request("POST", "/chat/completions", {**payload, **extra})
            except _BadRequest:         # сервер не знает этих параметров — повторяем без них
                data = self._request("POST", "/chat/completions", payload)
        else:
            data = self._request("POST", "/chat/completions", payload)
        try:
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError) as e:
            raise LMStudioError("Неожиданный формат ответа сервера.") from e
        if not isinstance(text, str):
            text = ""
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        usage = data.get("usage") or {}
        meta = {"seconds": time.time() - t0, "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "truncated": choice.get("finish_reason") == "length"}
        return text, meta

    def _ask(self, base: dict, messages: list[dict], schema: dict | None) -> dict:
        attempts = [True, False] if (schema and self.use_schema) else [False]
        for with_schema in attempts:
            payload = dict(base)
            if with_schema:
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "reference_tags", "schema": schema},
                }
            elif schema:
                payload["messages"] = self._with_schema_hint(messages, schema)
            try:
                return self._request("POST", "/chat/completions", payload)
            except _BadRequest as e:
                if with_schema:
                    self.use_schema = False  # сервер/модель не принимает json_schema — дальше без него
                    continue
                raise LMStudioError(f"Сервер отклонил запрос: {e}") from e
        raise LMStudioError("Не удалось получить ответ от модели.")

    # ---------- эмбеддинги ----------
    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.embed_model:
            raise LMStudioError("Не задана embedding-модель (--embed-model).")
        try:
            data = self._request("POST", "/embeddings", {"model": self.embed_model, "input": texts})
        except _BadRequest as e:
            raise LMStudioError(f"Embedding-запрос отклонён: {e}") from e
        items = sorted(data.get("data", []), key=lambda d: d.get("index", 0))
        if len(items) != len(texts):
            raise LMStudioError("Число векторов не совпало с числом текстов.")
        return [d["embedding"] for d in items]
