# Quiz Submission API Fix — `POST /api/v2/assignments/{id}/quiz-submission/`

## Problem

Production was receiving emails for `500 Internal Server Error` on the quiz submission endpoint.

**Root cause:** The `QuizSubmission` model enforces `unique_together = ["student", "reading_content", "assignment"]`.  
When a student (or the mobile app) submitted the same quiz twice — due to a network retry, double-tap, or app restart — Django's ORM raised an `IntegrityError` which was caught by the generic `except Exception` block and returned as a `500`.

---

## Scenarios — Before vs After

### Scenario 1 — First Submission

**Before:** `201 Created`  
**After:** `201 Created` *(no change)*

**Request:**
```json
POST /api/v2/assignments/5601/quiz-submission/
Authorization: Bearer <token>

{
  "reading_content": 3052,
  "score_percent": 80.0,
  "quiz_status": "quiz_submitted",
  "question_attempts": [
    { "question_id": 425, "attempts": 1, "hint_used": false, "final_selected_option": 1, "score_awarded": 20.0 }
  ]
}
```

**Response:**
```json
HTTP 201 Created

{
  "status": "success",
  "message": "Quiz submitted successfully.",
  "data": {
    "id": 47,
    "student_name": "Ananya Demo",
    "reading_content_title": "01_upto_005_words_001",
    "score_percent": 80.0,
    "question_attempts": [ ... ],
    "submitted_at": "2026-03-30T11:22:38+05:30"
  }
}
```

---

### Scenario 2 — Retry / Duplicate Submission

Happens when: the app retries on network timeout, student double-taps submit, or app restarts mid-request.

**Before:** `500 Internal Server Error` (triggered admin error email)  
**After:** `200 OK` — the existing submission is returned as-is (idempotent)

**Request:** *(same as first submission)*
```json
POST /api/v2/assignments/5601/quiz-submission/
Authorization: Bearer <token>

{ ... same payload ... }
```

**Response:**
```json
HTTP 200 OK

{
  "status": "success",
  "message": "Quiz already submitted. Returning existing submission.",
  "data": {
    "id": 47,
    "student_name": "Ananya Demo",
    "reading_content_title": "01_upto_005_words_001",
    "score_percent": 80.0,
    "question_attempts": [ ... ],
    "submitted_at": "2026-03-30T11:22:38+05:30"
  }
}
```

> The app receives the same data shape as `201` — no special handling needed on the client side.

---

### Scenario 3 — Race Condition (Two Concurrent Requests)

Happens when: two identical requests reach the server at the exact same millisecond, both pass the duplicate check simultaneously, and one wins the DB write while the other hits the `unique_together` constraint.

**Before:** `500 Internal Server Error`  
**After:** `200 OK` — the `IntegrityError` is caught, the existing submission is fetched and returned

**Response:**
```json
HTTP 200 OK

{
  "status": "success",
  "message": "Quiz already submitted. Returning existing submission.",
  "data": { ... existing submission ... }
}
```

---

### Scenario 4 — Invalid / Missing Payload

**Before:** `400 Bad Request`  
**After:** `400 Bad Request` *(no change)*

**Request:**
```json
POST /api/v2/assignments/5601/quiz-submission/
Authorization: Bearer <token>

{ "score_percent": 50.0 }
```

**Response:**
```json
HTTP 400 Bad Request

{
  "status": "failure",
  "message": {
    "reading_content": ["This field is required."],
    "question_attempts": ["This field is required."]
  }
}
```

---

### Scenario 5 — Unauthenticated Request

**Before:** `401 Unauthorized`  
**After:** `401 Unauthorized` *(no change)*

**Response:**
```json
HTTP 401 Unauthorized

{
  "status": "success",
  "message": "Authentication credentials were not provided.",
  "errors": [],
  "data": {}
}
```

---

## Summary Table

| Scenario | Before | After |
|---|---|---|
| First submission | `201 Created` | `201 Created` |
| Retry (network timeout / double-tap) | `500 Internal Server Error` | `200 OK` + existing submission returned |
| Race condition (two concurrent requests) | `500 Internal Server Error` | `200 OK` + existing submission (via `IntegrityError` fallback) |
| Invalid / missing payload | `400 Bad Request` | `400 Bad Request` |
| Unauthenticated | `401 Unauthorized` | `401 Unauthorized` |

---

## Files Changed

- `praccel/assignment/api/v2/views.py` — `QuizSubmissionAPIView.post()`
  - Added idempotency check: if submission exists for `(student, reading_content, assignment)`, return it with `200` immediately.
  - Changed `except IntegrityError` handler to also return `200` with existing data (race condition fallback).

- `praccel/assignment/api/v2/serializers.py` — `QuizSubmissionCreateSerializer`
  - Removed the blocking `validate()` duplicate check (which returned `400`); idempotency is now handled in the view.
