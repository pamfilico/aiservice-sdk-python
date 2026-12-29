# aiservice-sdk-python

Python SDK for the AI service: post a batch of inputs with your own JSON schema, get a receipt at once, and read the
answers when the models are done. The service knows nothing about your business: it answers the schema it is given
and hands each item's `metadata` back untouched. What an answer means (a threshold, a tier) stays with you.

## Overview

```mermaid
sequenceDiagram
    participant App as Your app
    participant AI as AI service
    App->>AI: decision_batches.create(schemas, items with metadata)
    AI-->>App: 202 receipt: batch_id, works (queued)
    AI->>AI: ask the models
    AI->>App: webhook every ~10 s: item.done / item.failed / batch.ended
    App->>AI: decision_batches.get(batch_id)  (the webhook is a nudge: read the answers back)
    AI-->>App: every work: metadata, state, result
```

## Install

```bash
poetry add "git+https://github.com/pamfilico/aiservice-sdk-python.git#v0.1.0"
```

## Keys

Posting a batch needs an **environment key** with `batches:write` (`ais_…`). The operator creates your user; you
create apps, environments and keys with the service's API. The SDK only does what an app does while it runs.

```python
from aiservice_sdk import AiService

ai = AiService(api_url="https://<your AI service>", api_key="ais_…")
ai.account.me()    # {"user": {...}, "key": {"prefix": "ais_c2Y6", "scopes": ["batches:read", "batches:write", ...]}}
```

## Quickstart

```python
schema = {
    "type": "object",
    "description": "Judge only from the text. A marketplace listing other shops is not a shop.",   # the prompt
    "properties": {
        "probability": {"type": "number", "minimum": 0, "maximum": 1, "description": "How likely it sells bicycles itself."},
        "kind": {"type": "string", "enum": ["shop", "marketplace", "other"]},
    },
    "required": ["probability", "kind"],
}
receipt = ai.decision_batches.create(
    user_id="client-42",
    callback_url="https://example.test/webhooks/decisions",
    schemas=[{"schema_id": "bike-shop-v1", "schema": schema}],
    items=[{"input": {"title": "Velo Corner", "category": "Bicycle shop"}, "metadata": {"item_id": "i-1"}}],
)
receipt["batch_id"]         # keep it
```

## Modes

| `mode` | `provider` | Notes |
|---|---|---|
| `decision` (default) | `openai_decisions` (default), `jev` | a decision model answers each field; the schema needs a 0–1 number or a string enum |
| `structured` | `openai` | an ordinary model writes the whole JSON; `model` (default `gpt-4o-mini`), `batched=True` for half price within 24 h |
| `echo` | `echo` | free, no model: the input comes back, for trying the whole flow |

## Items and metadata

Each item: `{"input": {...} or "text", "input_type": "dict" | "text" | "html", "metadata": {your ids}}`. One work per
item and schema; at most 1000 works per batch. `metadata` is never read by the service: it comes back with every
work, in the receipt, in `get` and in every webhook, and `works.page(metadata=...)` finds works by it.

Items the service will not take are in `receipt["refused"]` (`no_input`, `unknown_input_type`, …); the rest go ahead.

## What comes back

```python
batch = ai.decision_batches.get(batch_id)
for work in batch["works"]:
    work["metadata"]    # {"item_id": "i-1"}
    work["state"]       # queued | running | retrying | done | failed
    work["result"]      # {"probability": 0.95, "kind": "shop"} when done
    work["usage"]       # tokens and cost_usd
```

## The webhook

The service posts every ~10 s while a batch has news, with `X-Decision-Batch` and `X-Decision-Event` headers:
`{batch_id, user_id, event_id, state, counts, usage, events: [item.done | item.failed | batch.ended]}`. It is not
signed yet: treat it as a nudge and read the answers back with `decision_batches.get` using your key. The same post
can arrive twice: keep the `event_id`s you handled.

## Find works

```python
ai.works.page(metadata={"customer": "c-42"}, state="waiting")    # {"works": [...], "next_after": ...}
for work in ai.works.iterate(state="failed"):
    ...
```

## Usage

```python
ai.usage.get(group_by="user_id,mode")    # {"rows": [...], "total": {"works": ..., "cost_usd": ...}}
```

## Credits

Ask before posting a big batch: `ai.providers.credits("openai")` answers
`{"can_answer": false, "code": "no_credits", "note": "OpenAI has no credits left", …}` when the account is empty.

## Is the work moving?

`pulse()` answers with totals of the whole service: the workers seen in the last 90 seconds, what waits and since when,
what finished in the last hour, webhooks that could not be delivered, and paused providers. `health` only says the API
is up. Send a free `echo` item with `user_id` `"pulse"` now and then: it is counted apart, under `test`, and deleted
after a day.

## Errors

Every refusal raises `AiServiceError` with `status` and the service's `detail`: `401` no or wrong key, `403` a scope
missing, `404` not within the key's reach, `400` the request is wrong. `status` is `None` when the service could not
be reached.

## Versions

See `CHANGELOG.md`. Pin a tag.

## Develop

```bash
make test
```
