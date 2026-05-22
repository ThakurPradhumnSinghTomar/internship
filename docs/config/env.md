# Environment Variables

This document describes the environment variables required to run the Praccel backend.

---

## Core Django Settings

- `DJANGO_SECRET_KEY`  
  Secret key used by Django for cryptographic signing.

- `DJANGO_DEBUG`  
  Enables or disables debug mode.

- `ALLOWED_HOSTS`  
  Comma-separated list of allowed hosts.

---

## Database

- `DATABASE_URL`  
  PostgreSQL connection string.

Example:
```text
postgres://user:password@localhost:5432/praccel
``` 

### Redis

- `REDIS_URL`
Used by Celery and WebSockets.
```text
redis://localhost:6379/0
``` 
### Optional / Third-Party Services
- Firebase credentials
- Azure Speech Subscription Key 
- AWS keys  
- Email Host keys  


