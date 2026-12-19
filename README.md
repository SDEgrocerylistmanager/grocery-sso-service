[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE.md)

# grocery-sso-service

Process-centric service for the Grocery List Manager. It runs the OAuth 2.0 / OIDC
login flow against Authentik and validates the JWTs used by the other services.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/auth/login` | Redirects the browser to Authentik (state + PKCE) |
| GET | `/auth/callback` | Receives the code, exchanges it for tokens, checks the `id_token` |
| GET | `/auth/verify` | Validates `Authorization: Bearer <JWT>`, returns `sub`, username, email, `exp` |
| GET | `/auth/logout` | Redirects the browser to Authentik's logout (`OIDC_END_SESSION_URL`) |
| GET | `/auth/delete-account` | Redirects the browser to Authentik's account deletion flow (`OIDC_DELETE_ACCOUNT_URL`) |
| GET | `/health` | Liveness probe |

The full API is in [openapi.yaml](openapi.yaml) (regenerate it with
`python scripts/export_openapi.py`; a test fails if it is out of date). The running service
serves it as Swagger UI at `/docs`.

## How it works

The service never sees a password: users type their credentials only on Authentik.
It uses the **Authorization Code flow with PKCE**.

### Login flow

```mermaid
sequenceDiagram
    actor U as User (browser)
    participant S as grocery-sso-service
    participant A as Authentik
    participant F as Frontend

    U->>S: GET /auth/login
    Note over S: create random state and PKCE verifier, keep them in memory
    S-->>U: 307 redirect to Authentik (state, code_challenge)
    U->>A: open the login page, enter username and password
    A-->>U: redirect to /auth/callback?code=...&state=...
    U->>S: GET /auth/callback
    Note over S: state must be known and unused, then it is deleted
    S->>A: POST /token (code, client_secret, code_verifier)
    A-->>S: access_token + id_token (signed JWTs)
    Note over S: check the id_token signature with Authentik public keys
    S-->>U: 302 redirect to the frontend, tokens in the URL fragment
    U->>F: frontend reads the access token and keeps it in sessionStorage
```

Why each piece is there:

- **state**: a random value tied to one login attempt. A callback with an unknown or
  already used state is rejected (protects against CSRF).
- **PKCE** (`code_challenge` / `code_verifier`): binds the authorization code to the
  service that started the login, so a stolen code is useless.
- **client_secret**: sent only in the server-to-server token request, never to the browser.
- **URL fragment**: the part after `#` is not sent to servers and does not end up in logs.
  If `FRONTEND_URL` is not set, the callback returns the tokens as JSON instead.

### Logout

`GET /auth/logout` redirects the browser to Authentik's end-session endpoint of the
`grocery` application (`OIDC_END_SESSION_URL`). The frontend drops its own token first.
Authentik then runs the logout flow of the provider (`grocery-logout`, from the blueprint in
`grocery-deploy`): it closes the Authentik session, so the next login asks for the credentials
again and another user can log in, and goes back to the frontend.

### Account deletion

The frontend first deletes the app data (orchestrator `DELETE /api/v1/me`), drops its token,
then opens `GET /auth/delete-account`. It redirects the browser to the `grocery-unenrollment`
flow of Authentik (`OIDC_DELETE_ACCOUNT_URL`, blueprint in `grocery-deploy`): Authentik asks the
user to confirm, deletes the Authentik account and goes back to the frontend. The confirmation
is on Authentik's page on purpose: the flow is reached by a plain link, so without it any site
could delete the account of a logged-in user just by linking to it.

### Token validation flow

Other services (for example the orchestrator) call `GET /auth/verify` with the user's
token. Every check must pass, otherwise the answer is `401`.

```mermaid
flowchart TD
    A["GET /auth/verify<br/>Authorization: Bearer token"] --> B{"Header present?"}
    B -- no --> X["401 Missing bearer token"]
    B -- yes --> C["Get the public key from Authentik (JWKS, cached)"]
    C --> K{"Keys reachable?"}
    K -- no --> Y["503 Signing keys unavailable"]
    K -- yes --> D{"Signature valid<br/>and algorithm is RS256?"}
    D -- no --> Z["401 Invalid or expired token"]
    D -- yes --> E{"Not expired (exp)?<br/>Issuer (iss) is ours?<br/>Audience (aud) is our client?<br/>sub present?"}
    E -- no --> Z
    E -- yes --> OK["200 sub, username, email, exp"]
```

The `sub` returned here is the user id that the backend uses as the owner of grocery lists.

### Code map

| File | Role |
|---|---|
| `app/main.py` | The endpoints and how everything is wired together |
| `app/token_validator.py` | JWT checks (signature, `exp`, `iss`, `aud`, `sub`) |
| `app/state_store.py` | In-memory, single-use storage for `state` and the PKCE verifier |
| `app/config.py` | Settings read from environment variables |
| `app/schemas.py` | JSON response models used in the OpenAPI file |

## Configuration (environment variables)

| Variable | Default | Notes |
|---|---|---|
| `OIDC_CLIENT_SECRET` | – (required) | Secret of the Authentik provider. If not set, `AUTHENTIK_OIDC_CLIENT_SECRET` is used (the name in the shared `.env` of `grocery-deploy`, also read by the Authentik blueprint) |
| `OIDC_CLIENT_ID` | `grocery-sso` | |
| `OIDC_BASE_URL` | `http://localhost:9000` | Base for the Authentik URLs below |
| `OIDC_ISSUER` | `<base>/application/o/grocery/` | Must equal the `iss` claim in tokens |
| `OIDC_AUTHORIZE_URL` | `<base>/application/o/authorize/` | Opened by the **browser** |
| `OIDC_TOKEN_URL` | `<base>/application/o/token/` | Called by the **service** |
| `OIDC_JWKS_URL` | `<base>/application/o/grocery/jwks/` | Called by the **service** |
| `OIDC_REDIRECT_URI` | `http://localhost:8002/auth/callback` | Must match the Authentik provider |
| `OIDC_END_SESSION_URL` | `<base>/application/o/grocery/end-session/` | Authentik logout, opened by the **browser** (`/auth/logout`) |
| `OIDC_DELETE_ACCOUNT_URL` | `<base>/if/flow/grocery-unenrollment/` | Authentik account deletion, opened by the **browser** (`/auth/delete-account`) |
| `FRONTEND_URL` | – (optional) | If set, `/auth/callback` redirects here with the tokens in the URL fragment (`#access_token=...`); if not set it returns them as JSON |

The defaults are for running the service alone, with Authentik on `localhost:9000`. In the full
stack (`grocery-deploy`) the browser goes through the HTTPS reverse proxy, while this service
reaches Authentik inside the Docker network, and Authentik is served under `/auth/`. So the
authorize and end-session URLs start with `https://grolim-server/auth/`, and the token and JWKS
URLs with `http://authentik-server:9000/auth/`. Authentik puts in the `iss` claim the host it was
called with, and the token is requested by this service, so `OIDC_ISSUER` is
`http://authentik-server:9000/auth/application/o/grocery/` (see the `.env.example` of
`grocery-deploy`). The redirect URI is `https://grolim-server/sso/auth/callback`.

The proxy serves this service under `/sso/`: `grocery-deploy` sets `UVICORN_ROOT_PATH=/sso`, so
that the Swagger UI at `/sso/docs` finds its OpenAPI document.

## Run locally

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
OIDC_CLIENT_SECRET=... uvicorn app.main:create_app --factory --port 8002
```

## Docker image

CI runs the tests and, on `main`, publishes
`ghcr.io/sdegrocerylistmanager/grocery-sso-service:latest`.

## Authors
- Palmieri Filippo @FilizZPalm
- Radice Lorenzo @radix54

## License
Copyright (C) 2026  Palmieri Filippo, Radice Lorenzo

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
