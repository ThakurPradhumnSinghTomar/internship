# Praccel Backend

This repository contains the **core backend service** powering the Praccel platform.

The backend is responsible for:
- User authentication and role management
- Assignments, classrooms, and school workflows
- Audio processing and evaluation
- Real-time communication via WebSockets
- Background task processing and notifications

This documentation is intended for **developers, DevOps engineers, and future maintainers** of the system.

---

## Tech Stack

- **Framework**: Django, Django REST Framework  
- **Async Tasks**: Celery  
- **Realtime / WebSockets**: Django Channels  
- **Database**: PostgreSQL  
- **Cache / Message Broker**: Redis  
- **Deployment**: ASGI (Daphne / Gunicorn), Nginx  

---

## Quick Start (Local Development)

Follow the steps below to run the backend locally for development.


```bash
    git clone https://github.com/palerutech/praccel-backend.git
    cd praccel-backend
    
    # Create and activate a virtual environment
    python3 -m venv venv
    source venv/bin/activate

    # install dependencies
    pip install -r requirements/local.txt

    # Run database migrations
    python manage.py migrate

    # Start the development server (HTTP)
    python manage.py runserver

    # if u want asyncronous support Run ASGI server (WebSockets & async support)
    daphne config.asgi:application

    # For Background Tasks (Celery)
    # Start a Celery worker
    celery -A config worker -l info

    # Start Celery Beat
    celery -A config beat -l info

``` 




