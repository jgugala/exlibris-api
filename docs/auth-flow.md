# Authentication flow

Login with the OAuth2 password flow, then an authenticated request with the returned
bearer token. Swagger UI's "Authorize" dialog performs the same login.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant A as API
    participant DB as Database

    Note over C,DB: Login
    C->>A: POST /auth/token (form: username=email, password)
    A->>DB: SELECT user WHERE email = lowercased email
    DB-->>A: user or none
    alt unknown email
        A->>A: verify against a dummy hash (same timing)
        A-->>C: 401 "Incorrect email or password"
    else wrong password
        A->>A: Argon2 verify fails
        A-->>C: 401 "Incorrect email or password"
    else valid credentials
        A->>A: sign JWT (HS256, sub = user id, exp = now + 30 min)
        A-->>C: 200 {access_token, token_type: "bearer"}
    end

    Note over C,DB: Authenticated request
    C->>A: GET /me (Authorization: Bearer <token>)
    alt no Authorization header
        A-->>C: 401 "Not authenticated"
    else bad signature, malformed or expired token
        A-->>C: 401 "Could not validate credentials"
    else valid token
        A->>DB: SELECT user WHERE id = sub
        DB-->>A: user or none
        alt user deleted
            A-->>C: 401 "Could not validate credentials"
        else user found
            A-->>C: 200 UserRead
        end
    end
```

Every 401 carries `WWW-Authenticate: Bearer`. In code, the second part is the dependency
chain `OAuth2PasswordBearer` → `get_current_user` (`CurrentUserDep`) in
`src/exlibris/dependencies.py`.
