# 0007: JWT access tokens

- Status: accepted
- Date: 2026-11-30

## Context

After registration (ADR 0006), users need to log in and send their identity with each request. The OAuth2 password flow fits a first-party API and is what Swagger UI's "Authorize" dialog supports. The token format and how it is checked decide what a leaked secret or token can do and whether a logout is possible.

## Decision

`POST /auth/token` takes the OAuth2 password form and returns a stateless JWT access token signed with HS256. The token holds only `sub` (the user id as a string) and `exp` (30 minutes by default, `ACCESS_TOKEN_EXPIRE_MINUTES`). The signing key is the required `JWT_SECRET` setting, at least 32 characters, read once at startup and provided through `Depends()`. Decoding accepts HS256 only and requires both claims. Every request looks the user up by id, so a deleted account stops working at once; the `users` table uses SQLite `AUTOINCREMENT` so that a deleted user's id, and with it their tokens, never passes to a new account. Login answers 401 with one message for an unknown email and a wrong password. An unknown email is verified against a dummy hash so that response time does not reveal which addresses have accounts.

## Consequences

Tokens cannot be revoked before they expire: a leaked token works for up to 30 minutes, and logging out only means discarding the token on the client. Refresh tokens come with the JWT lifecycle work in stage 8; server-side revocation is not planned. Changing `JWT_SECRET` invalidates every issued token, which is also the emergency response to a leak. HS256 needs one shared secret on every instance; switching to an asymmetric algorithm (RS256/EdDSA) would only matter if other services had to verify tokens.
