# Authentication

Every API route needs a tenant key; production hides the interactive docs; the health route stays open for the hosting platform.

## Sub-features

- `auth-missing` no key returns 401.
- `auth-wrong` a wrong key returns 401.
- `auth-unknown-path` an unknown path without a key returns 401, not 404.
- `auth-docs` `/docs` and `/openapi.json` return 404 in production.
- `auth-health` `/health` returns 200 without a key.

## How to get to it (user POV)

- Any API call, with or without the `X-API-Key` header.

## Driving it with control.py

Preconditions: a healthy run (production mode is the helper's default).

- **Missing.** Run `C call GET /api/v1/forensics/audit --tenant none --save auth-missing`. 401.
- **Wrong.** Run `C call GET /api/v1/forensics/audit --tenant wrong --save auth-wrong`. 401.
- **Unknown path.** Run `C call GET /api/v1/nope --tenant none --save auth-unknown`. 401.
- **Docs.** Run `C call GET /docs --tenant none --save auth-docs` and the same for `/openapi.json`. 404 both.
- **Health.** Run `C call GET /health --tenant none --save auth-health`. 200 with `status` `ok`.

## Gotchas

- In development mode docs are open; only a production-mode run proves `auth-docs`.
