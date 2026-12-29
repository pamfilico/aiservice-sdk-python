"""The SDK's entry point: one client for one install of the AI service, its routes grouped as the service's are.

    ai = AiService(api_url="https://<your AI service>", api_key="ais_…")

    ai.health()                                         the only route that needs no key
    ai.account.me()
    ai.apps.list() · get(id)
    ai.keys.list()
    ai.decision_batches.create(user_id, callback_url, schemas, items, mode, provider, model, batched) · get(id)
    ai.works.page(**filters) · list(**filters) · iterate(**filters)
    ai.providers.credits("openai")
    ai.usage.get(group_by, app_id, environment_id, since, until)

Why an SDK with its own address and key: the service can be installed anywhere, so the SDK knows no address of its
own. A caller builds one client from its own settings and passes nothing else.

The service knows nothing about the caller's business: it answers the schema it is given, for the inputs it is
given, and hands back each item's ``metadata`` untouched. Thresholds and what an answer means stay with the caller.

Plain HTTP over ``requests``: every call is ``request()``, so one place sends the key, the timeout and reads errors.
Does NOT save anything or retry, and does NOT set accounts up (users, apps, keys: the operator's work).
"""
from __future__ import annotations

from typing import Any

import requests

from aiservice_sdk.errors import AiServiceError
from aiservice_sdk.namespaces import Account, Apps, DecisionBatches, Keys, Providers, Usage, Works

#: Seconds per call: the service answers at once (the models are asked after the answer)
TIMEOUT = 20


class AiService:
    def __init__(self, api_url: str, api_key: str | None = None, timeout: float = TIMEOUT):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.account = Account(self)
        self.apps = Apps(self)
        self.keys = Keys(self)
        self.decision_batches = DecisionBatches(self)
        self.works = Works(self)
        self.providers = Providers(self)
        self.usage = Usage(self)

    def __repr__(self) -> str:
        return f"AiService({self.api_url!r})"          # never the key

    def _headers(self) -> dict:
        if not self.api_key:
            raise AiServiceError("no key for the AI service (AiService(api_key=…))")
        return {"Authorization": f"Bearer {self.api_key}"}

    def request(self, method: str, path: str, params: dict | None = None, body: Any = None,
                ok: tuple = (200,)) -> Any:
        """One call. Returns the JSON answer (None for an empty one) when the status is in ``ok``; else raises
        AiServiceError with the status and the service's ``detail``."""
        try:
            response = requests.request(method, f"{self.api_url}{path}", params=params, json=body,
                                        headers=self._headers(), timeout=self.timeout)
        except requests.RequestException as error:
            raise AiServiceError(f"{method} {path}: the service could not be reached: {error}") from error
        answer = None
        if response.content:
            try:
                answer = response.json()
            except ValueError:
                answer = response.text
        if response.status_code in ok:
            return answer
        detail = answer.get("detail", answer) if isinstance(answer, dict) else answer
        raise AiServiceError(f"{method} {path}: HTTP {response.status_code}: {str(detail)[:300]}",
                             status=response.status_code, detail=detail)

    def health(self) -> dict:
        """{"status": "ok"} when the service is up. Needs no key."""
        try:
            response = requests.get(f"{self.api_url}/health", timeout=self.timeout)
        except requests.RequestException as error:
            raise AiServiceError(f"GET /health: the service could not be reached: {error}") from error
        if response.status_code != 200:
            raise AiServiceError(f"GET /health: HTTP {response.status_code}", status=response.status_code)
        return response.json()

    def pulse(self) -> dict:
        """Is the work moving? Totals of the whole service: ``turn`` (whose workers take the work), ``workers`` seen in
        the last 90 s, ``works`` (waiting, oldest_waiting_at, running, done_last_hour, failed_last_hour,
        last_finished_at, …), ``webhooks`` not delivered, ``paused_providers``, and ``test`` (works sent with
        user_id "pulse", counted apart and deleted after a day)."""
        return self.request("GET", "/pulse")
