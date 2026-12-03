# Entity-relationship diagram

`Book` is a shared catalog entry (ADR 0002). Each user's reading status, rating and review for a book live in `shelf_entries` (ADR 0009), one row per user and book. Deleting a user or a book deletes its shelf entries (`ON DELETE CASCADE`).

```mermaid
erDiagram
    users ||--o{ shelf_entries : "has on shelf"
    books ||--o{ shelf_entries : "is shelved as"

    books {
        int id PK
        string isbn UK "13 chars max, indexed"
        string title "255 chars max"
        string author "255 chars max"
        int pages "nullable"
        datetime created_at "UTC"
    }
    users {
        int id PK
        string email UK "320 chars max, stored lowercase, indexed"
        string password_hash "Argon2id, 255 chars max"
        bool is_admin "default false"
        datetime created_at "UTC"
    }
    shelf_entries {
        int id PK "never exposed by the API"
        int user_id FK "users.id, on delete cascade"
        int book_id FK "books.id, on delete cascade, indexed"
        string status "want_to_read | reading | read, default want_to_read"
        int rating "nullable, 1-5 validated by the API"
        text review "nullable"
        datetime created_at "UTC"
    }
```

`(user_id, book_id)` is unique: a book is on a user's shelf at most once.
