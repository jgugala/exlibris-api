# 0009: Reading data lives in per-user shelf entries

- Status: accepted
- Date: 2026-12-03

## Context

ADR 0002 made `Book` a shared catalog entry and deferred the design of the per-user tables to stage 3. Reading status, rating and review describe one user's relation to a book. Reviews will later need moderation and a live feed, which could justify a table of their own.

## Decision

A `shelf_entries` table links a user to a book, unique per `(user_id, book_id)`, and holds `status`, `rating` and `review`. Reviews stay a column for now. They move to their own table, with a public id (ADR 0005), when moderation needs to address them. Entries are addressed by book (`/me/shelf/{book_id}`), and the API never exposes their integer id or `user_id`. Another user's entry answers 404, not 403, so a response does not reveal what is on other shelves. Both foreign keys use `ON DELETE CASCADE`, and SQLite enforces it through `PRAGMA foreign_keys=ON` on every app connection. Migrations run with foreign keys off, because a batch rebuild of `books` would otherwise cascade-delete its shelf entries. The migration drops the old columns from `books` without copying their values, since no owner can be assigned to them.

## Consequences

Each user has an independent shelf, and book details are stored once. Reading data from stages 1–2 is lost on upgrade, which is accepted for a development database. Filtering by status or rating now joins `shelf_entries` with `books`. It moves to `GET /me/shelf` (#28), and `GET /books` keeps only the author filter. A per-book average rating is computed from the entries when it is needed.
