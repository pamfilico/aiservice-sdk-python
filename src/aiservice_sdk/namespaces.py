"""One class per group of the service's routes, in the same order as its docs. Each method is one route.

    account           GET /me
    apps              GET /apps · GET /apps/{id}
    keys              GET /keys
    decision_batches  POST /decision-batches · GET /decision-batches/{id}
    works             GET /works (one page, or every page) · GET /works/waiting · POST /works/{id}/now
    providers         GET /providers/{key}/credits
    usage             GET /usage

Only what an app does while it runs. Setting an account up (users, apps, environments, keys, pausing) is the
operator's work, done once, and is left out on purpose: an app's key should never need the scopes to make keys or
apps.

Every method returns the service's JSON as it is (dicts and lists).
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    from aiservice_sdk.client import AiService

#: A batch's modes: "decision" (a decision model, one question per field) or "structured" (a model writes the JSON)
MODES = ("decision", "structured")


def _when(value: datetime | str | None) -> str | None:
    """A time as the service reads it (ISO 8601)."""
    return value.isoformat() if isinstance(value, datetime) else value


def _without_empty(params: dict) -> dict:
    return {name: value for name, value in params.items() if value is not None}


class _Namespace:
    def __init__(self, service: "AiService"):
        self._service = service

    def _call(self, method: str, path: str, params: dict | None = None, body=None, ok: tuple = (200,)):
        return self._service.request(method, path, params=params, body=body, ok=ok)


class Account(_Namespace):
    def me(self) -> dict:
        """The user and the key in use. Example: {"user": {"email": …}, "key": {"prefix": "ais_c2Y6", "scopes": […]}}."""
        return self._call("GET", "/me")


class Apps(_Namespace):
    def list(self) -> list:
        """The apps within the key's reach, with their environments."""
        return self._call("GET", "/apps")

    def get(self, app_id: str) -> dict:
        return self._call("GET", f"/apps/{app_id}")


class Keys(_Namespace):
    def list(self) -> list:
        """The keys within reach, by prefix only: a key is shown once, when it is made."""
        return self._call("GET", "/keys")


class DecisionBatches(_Namespace):
    def create(self, user_id: str, callback_url: str, schemas: list[dict], items: list[dict], mode: str = "decision",
               provider: str | None = None, model: str | None = None, batched: bool | None = None) -> dict:
        """Post one batch: every item is answered against every schema. Returns the receipt at once (202): batch_id,
        status_url, every work with its ``metadata``, and ``refused`` (items it would not take, with the reason).

        ``schemas``: [{"schema_id": "bike-shop-v1", "schema": {"type": "object", "description": <the prompt>,
        "properties": {…}}}]. The schema's ``description`` is what the model is told; each field's says what it holds.
        ``items``: [{"input": {…} or "text", "input_type": "dict" | "text" | "html", "metadata": {your ids}}].
        ``mode``: "decision" (default; ``provider`` "openai_decisions" or "jev") or "structured" (``provider``
        "openai", ``model``, ``batched`` for half price within 24 h) or "echo" (free, no model: the input comes back).
        """
        body = {"user_id": user_id, "callback_url": callback_url, "mode": mode, "schemas": schemas, "items": items}
        if provider:
            body["provider"] = provider
        if model:
            body["model"] = model
        if batched is not None:
            body["batched"] = batched
        return self._call("POST", "/decision-batches", body=body, ok=(202,))

    def get(self, batch_id: str) -> dict:
        """The batch now: state, counts, usage, every work (metadata, state, result, errors, usage) and the webhooks
        sent. Example work: {"metadata": {"item_id": "i-1"}, "state": "done", "result": {"probability": 0.95}}."""
        return self._call("GET", f"/decision-batches/{batch_id}")


class Works(_Namespace):
    def page(self, metadata: dict | None = None, state: str | None = None, schema_id: str | None = None,
             batch_id: str | None = None, after: str | None = None, limit: int | None = None) -> dict:
        """One page: {"works": [...], "next_after": id | None}. ``metadata``: matched by containment, e.g.
        {"customer": "c-42"}; ``state``: "done,failed", or "waiting" (queued, running, retrying)."""
        params = {"metadata": json.dumps(metadata) if metadata is not None else None, "state": state,
                  "schema_id": schema_id, "batch_id": batch_id, "after": after, "limit": limit}
        return self._call("GET", "/works", params=_without_empty(params))

    def list(self, **filters) -> list:
        """The works of one page (filters as ``page``)."""
        return self.page(**filters).get("works") or []

    def iterate(self, **filters) -> Iterator[dict]:
        """Every work matching, page after page. Example: for work in ai.works.iterate(state="failed"): …"""
        after = filters.pop("after", None)
        while True:
            page = self.page(after=after, **filters)
            yield from page.get("works") or []
            after = page.get("next_after")
            if not after:
                return


    def waiting(self, user_id: str | None = None, lane: str | None = None, state: str | None = None,
                schema_id: str | None = None, search: str | list[str] | None = None, page: int = 1,
                page_size: int = 25) -> dict:
        """What is not answered yet, the longest waiting first: {"works": [...], "total": 41, "page": 1, "page_size":
        25}. ``user_id``: your own user on the batch; ``lane``: "batched" (half price, within 24 h) or "live";
        ``search``: any of these in the metadata or the schema_id."""
        params = {"user_id": user_id, "lane": lane, "state": state, "schema_id": schema_id, "search": search or None,
                  "page": page, "page_size": page_size}
        return self._call("GET", "/works/waiting", params=_without_empty(params))

    def now(self, work_id: str, user_id: str | None = None) -> dict:
        """Do not wait for the batch price: ask this work live, at the normal price, with everything sent in the same
        provider batch. Example: {"moved": 2, "outcome": "asked_now"}; "answering", "already_live" and "finished" moved
        nothing. Asking twice is safe. ``user_id``: only when it was posted for this user of yours (else 404)."""
        return self._call("POST", f"/works/{work_id}/now", params=_without_empty({"user_id": user_id}))


class Providers(_Namespace):
    def credits(self, provider: str = "openai") -> dict:
        """Can the provider answer now? Ask before posting a big batch. Example with an empty account:
        {"provider": "openai", "can_answer": False, "code": "no_credits", "note": "OpenAI has no credits left", …}.
        Raises AiServiceError with status 502 when the provider could not be asked."""
        return self._call("GET", f"/providers/{provider}/credits")


class Usage(_Namespace):
    def get(self, group_by: str | None = None, app_id: str | None = None, environment_id: str | None = None,
            since: datetime | str | None = None, until: datetime | str | None = None) -> dict:
        """What was spent within the key's reach, grouped. ``group_by``: e.g. "user_id,mode" or "schema"."""
        params = {"group_by": group_by, "app_id": app_id, "environment_id": environment_id, "since": _when(since),
                  "until": _when(until)}
        return self._call("GET", "/usage", params=_without_empty(params))
