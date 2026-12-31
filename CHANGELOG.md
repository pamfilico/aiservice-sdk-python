# Changelog

Versions are git tags (`vX.Y.Z`); install one with
`poetry add "git+https://github.com/pamfilico/aiservice-sdk-python.git#vX.Y.Z"`. The version is also in
`pyproject.toml` and `aiservice_sdk.__version__`: change all three together.

## v0.4.0

- `works.waiting(...)`: what is not answered yet, filtered, a page at a time, with the total.
- `works.now(work_id)`: do not wait for the batch price, ask it live.

## v0.3.0

- `pulse()`: is the work moving (workers alive, what waits, what finished, webhooks not delivered).
- `mode="echo"`: free, the input comes back.

## v0.2.0

- `providers.credits("openai")`: can the provider answer now, or is the account out of credits.
- A work the service could not run for lack of credits is `failed` with `reason` `no_credits`.

## v0.1.0

- `AiService(api_url, api_key)`, the service's routes in namespaces: `account.me`, `apps.list|get`, `keys.list`,
  `decision_batches.create|get`, `works.page|list|iterate` (found by metadata), `usage.get`, and `health()`.
- `AiServiceError(message, status, detail)` for every refusal or unreachable service.
- No address of its own and no account set-up (users, apps, keys).
