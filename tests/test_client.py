"""The SDK against a fake service: no network. ``requests.request`` is replaced by ``fake``, which records what each
call SENDS and answers what the test says (shapes from the service's docs/api.md).

The table pins every SDK method to its route: a wrong path, method, body or header fails here, not at the caller.
"""
import pytest

import aiservice_sdk.client as client_module
from aiservice_sdk import AiService, AiServiceError

URL = "https://api.example.test"
KEY = {"Authorization": "Bearer ais_test"}


class Answer:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = body
        self.content = b"" if body is None else b"x"
        self.text = str(body)

    def json(self):
        return self._body


@pytest.fixture
def fake(monkeypatch):
    class Fake(list):
        answer = Answer(200, {})

    calls = Fake()

    def request(method, url, params=None, json=None, headers=None, timeout=None):
        calls.append({"method": method, "url": url, "params": params, "body": json, "headers": headers})
        return calls.answer

    monkeypatch.setattr(client_module.requests, "request", request)
    return calls


@pytest.fixture
def ai():
    return AiService(URL + "/", "ais_test")


SCHEMA = {"schema_id": "bike-shop-v1",
          "schema": {"type": "object", "description": "Judge only from the text.",
                     "properties": {"probability": {"type": "number", "minimum": 0, "maximum": 1}}}}
ITEM = {"input": "Title: Velo Corner", "input_type": "text", "metadata": {"item_id": "i-1", "customer": "c-42"}}


@pytest.mark.parametrize("call, method, path, params, body", [
    (lambda ai: ai.account.me(), "GET", "/me", None, None),
    (lambda ai: ai.apps.list(), "GET", "/apps", None, None),
    (lambda ai: ai.apps.get("app-1"), "GET", "/apps/app-1", None, None),
    (lambda ai: ai.keys.list(), "GET", "/keys", None, None),
    (lambda ai: ai.decision_batches.get("b-1"), "GET", "/decision-batches/b-1", None, None),
    (lambda ai: ai.works.page(metadata={"customer": "c-42"}, state="waiting"), "GET", "/works",
     {"metadata": '{"customer": "c-42"}', "state": "waiting"}, None),
    (lambda ai: ai.providers.credits(), "GET", "/providers/openai/credits", None, None),
    (lambda ai: ai.usage.get(group_by="user_id,mode"), "GET", "/usage", {"group_by": "user_id,mode"}, None),
])
def test_each_method_asks_its_route(fake, ai, call, method, path, params, body):
    call(ai)
    sent = fake[-1]
    assert (sent["method"], sent["url"], sent["params"] or None, sent["body"]) == (method, URL + path, params, body)
    assert sent["headers"] == KEY


def test_create_posts_the_batch_and_returns_the_receipt(fake, ai):
    fake.answer = Answer(202, {"batch_id": "b-1", "works": [{"metadata": ITEM["metadata"], "state": "queued"}],
                               "refused": []})
    receipt = ai.decision_batches.create("client-42", "https://example.test/hook", [SCHEMA], [ITEM],
                                         mode="structured", provider="openai", model="gpt-4o-mini", batched=False)
    assert receipt["batch_id"] == "b-1"
    sent = fake[-1]
    assert (sent["method"], sent["url"]) == ("POST", URL + "/decision-batches")
    assert sent["body"] == {"user_id": "client-42", "callback_url": "https://example.test/hook", "mode": "structured",
                            "schemas": [SCHEMA], "items": [ITEM], "provider": "openai", "model": "gpt-4o-mini",
                            "batched": False}


def test_create_leaves_out_what_was_not_given(fake, ai):
    fake.answer = Answer(202, {"batch_id": "b-1"})
    ai.decision_batches.create("client-42", "https://example.test/hook", [SCHEMA], [ITEM])
    assert fake[-1]["body"] == {"user_id": "client-42", "callback_url": "https://example.test/hook",
                                "mode": "decision", "schemas": [SCHEMA], "items": [ITEM]}


def test_a_refusal_raises_with_the_status_and_the_services_words(fake, ai):
    fake.answer = Answer(400, {"detail": "schema 'x': the schema has no field a decision model can answer"})
    with pytest.raises(AiServiceError) as raised:
        ai.decision_batches.create("client-42", "https://example.test/hook", [SCHEMA], [ITEM])
    assert raised.value.status == 400
    assert "no field a decision model can answer" in raised.value.detail


def test_iterate_follows_next_after(fake, ai):
    pages = iter([Answer(200, {"works": [{"work_id": "w-1"}], "next_after": "w-1"}),
                  Answer(200, {"works": [{"work_id": "w-2"}], "next_after": None})])

    def answer_next(*args, **kwargs):
        fake.append(kwargs)
        return next(pages)

    client_module.requests.request = answer_next
    assert [work["work_id"] for work in ai.works.iterate(state="done")] == ["w-1", "w-2"]


def test_no_key_raises_before_any_call(fake):
    with pytest.raises(AiServiceError):
        AiService(URL, None).account.me()
    assert fake == []


def test_the_key_is_never_in_repr():
    assert "ais_test" not in repr(AiService(URL, "ais_test"))


def test_pulse_asks_the_service(fake, ai):
    fake.answer = Answer(200, {"turn": "production", "workers": []})
    assert ai.pulse() == {"turn": "production", "workers": []}
    assert (fake[0]["method"], fake[0]["url"], fake[0]["headers"]) == ("GET", URL + "/pulse", KEY)


def test_what_waits_and_asking_one_now(fake, ai):
    fake.answer = Answer(200, {"works": [], "total": 0, "page": 2, "page_size": 25})
    assert ai.works.waiting(user_id="c-1", lane="batched", search=["a", "b"], page=2)["total"] == 0
    assert (fake[0]["method"], fake[0]["url"]) == ("GET", URL + "/works/waiting")
    assert fake[0]["params"] == {"user_id": "c-1", "lane": "batched", "search": ["a", "b"], "page": 2, "page_size": 25}
    fake.answer = Answer(200, {"moved": 1, "outcome": "asked_now"})
    assert ai.works.now("w-1", user_id="c-1")["outcome"] == "asked_now"
    assert (fake[1]["method"], fake[1]["url"], fake[1]["params"]) == ("POST", URL + "/works/w-1/now", {"user_id": "c-1"})
