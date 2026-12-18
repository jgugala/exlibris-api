# 0010: Admin role and catalog access

- Status: accepted
- Date: 2026-12-17

## Context

With accounts and per-user shelves in place (ADR 0006, 0009), the shared catalog needs rules for who may change it. Users add books to their shelf by ISBN (roadmap), so a book missing from the catalog must be addable without waiting for someone else. Editing or deleting a shared book affects every shelf that holds it. The `users.is_admin` flag exists, but nothing grants it, and the first admin cannot be created through an API that needs an admin.

## Decision

Anyone may read the catalog. Any logged-in user may add a book (`POST /books`), since from stage 4 the details come from Open Library and only an ISBN is sent. Editing and deleting move to `/admin/books/{id}`, and deleting a book removes its shelf entries (ON DELETE CASCADE, ADR 0009). The `/admin` router is guarded as a whole by `dependencies=[Depends(get_admin)]`, where `get_admin` builds on `get_current_user`, so a route added there later cannot be left unprotected. A missing or invalid token answers 401 and a non-admin 403; the admin paths are public in `/openapi.json`, so a 404 would hide nothing. Registration never sets `is_admin`. An operator grants it on the server with `exlibris grant-admin <email>`, which needs only the database settings.

## Consequences

Until stage 4, a user can add a book with made-up details. An admin can correct or delete it. A curated catalog (admin-only `POST /books`) was rejected: it would block adding a book by ISBN. Revoking admin rights and moderating reviews are not covered yet. Reviews need to become their own resource first (ADR 0009).
