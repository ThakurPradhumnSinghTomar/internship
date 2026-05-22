# Project Architecture

This document provides a high-level overview of the Praccel backend architecture.

---

## High-Level Overview

The backend is built as a modular Django project with clearly separated domain apps.
Each app owns its data models, APIs, and business logic.

---

## Core Components

### Django & REST API
- Handles HTTP requests
- Exposes REST endpoints for frontend and mobile clients

### WebSockets (Django Channels)
- Used for real-time classroom and live interactions
- Backed by Redis

### Background Tasks (Celery)
- Handles long-running and async operations
- Uses Redis as the message broker

---

## Data Flow (Simplified)

Client → API → Database  
Client → WebSocket → Redis  
API → Celery → Redis → Worker  

---

## Design Principles

- Domain-driven app separation
- Async processing for heavy workloads
- Clear staging → production promotion
