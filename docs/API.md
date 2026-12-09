# beav API v1: API Documentation

beav is a volunteer registration platform. This document describes its REST API. It grew out of our
Assignment 2 prototype (`api-prototype`), so the response format, error codes, validation rules,
demo tokens and the forms resource work the same way. What changed: data is stored in a database,
users have real accounts, and forms belong to **organizations** instead of single users.

- **Base URL (local):** `http://127.0.0.1:8000`
- **API prefix:** `/api/v1`
- **Interactive docs (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Greeting page:** `http://127.0.0.1:8000/api/v1/greeting`
- **Data:** in a database. Reset the demo data with `python -m app.seed --reset`.
- **Postman:** `docs/postman_collection.json` (71 requests, 193 tests)

---

## Contents

1. [Authentication](#1-authentication)
2. [Authorization rules](#2-authorization-rules)
3. [Response format](#3-response-format)
4. [Error codes](#4-error-codes)
5. [The Form resource](#5-the-form-resource)
6. [Validation rules](#6-validation-rules)
7. [Endpoints](#7-endpoints)
8. [Demo data](#8-demo-data)
9. [What changed since the prototype](#9-what-changed-since-the-prototype)

---

## 1. Authentication

Every endpoint except `register`, `login`, `health`, `greeting` and viewing an invitation needs a token:

```http
Authorization: Bearer <token>
```

**Real tokens.** `POST /api/v1/auth/register` and `POST /api/v1/auth/login` return a token. It is valid
for 7 days. Only a SHA-256 hash of it is stored in the database.

**Demo tokens from the prototype.** While `DEV_MODE=true` (the default for local development), the
prototype's three fixed tokens still work. They are mapped to seeded accounts:

| Token | Account | Who it is |
|---|---|---|
| `user-a-token` | `greenbaku` | Owner of "Green Baku" (prototype's User A) |
| `user-b-token` | `helpganja` | Owner of "Help Ganja" (prototype's User B) |
| `admin-token` | `admin` | Platform administrator |

With `DEV_MODE=false` they are rejected like any other wrong token.

A request gets **`401 Unauthorized`** when:

| Case | Example header | Message |
|---|---|---|
| Header is missing | *(none)* | `Authentication token is missing. Send 'Authorization: Bearer <token>'.` |
| Header is not in `Bearer <token>` format | `Authorization: user-a-token` | `Authorization header must be in the format 'Bearer <token>'.` |
| Token is unknown or expired | `Authorization: Bearer abc` | `Authentication token is invalid.` |

401 responses include the header `WWW-Authenticate: Bearer`.

**Telegram verification (FR-09).** A new account can log in but gets `403 NOT_VERIFIED` on almost
every endpoint until it links a Telegram account through the beav bot. One Telegram account can be
linked to only one beav account (`409 DUPLICATE_TELEGRAM` otherwise). In `DEV_MODE`,
`POST /api/v1/auth/telegram/dev-verify` simulates the bot.

---

## 2. Authorization rules

| Who | Can do |
|---|---|
| Volunteer | Browse published forms, apply, see own applications, join groups and chat |
| Organization `owner` | Everything in their organization: forms, applications, groups, analytics, members, invitations, settings |
| Organization `manager` | Forms, applications, groups, analytics |
| Organization `reviewer` | Applications and analytics |
| Platform admin | Read and manage **every form** (like the prototype's admin), monitoring events, reports, suspending users. Admins do **not** see volunteers' applications. |

### Why we return `404` instead of `403` for another organization's data

Same decision as in the prototype (FR-14). A `403` would say "this exists, you just can't see it".
A `404` reveals nothing. So when someone outside an organization opens its draft form, edits or
deletes its forms, or opens its applications, analytics or member list, the answer is `404 NOT_FOUND`.

We use `403 FORBIDDEN` only for people *inside* an organization whose role is not enough (for example
a reviewer trying to edit a form), because they already know the data exists.

Published and closed forms are public to every logged-in user (volunteers need to find them).
Drafts are visible only to their organization and the admin.

### Check order

Like the prototype: **token (401) → body (400) → access (404) → duplicate (409)**.
A request with a bad token always gets 401, even if its body is also invalid.

---

## 3. Response format

Success:

```json
{
  "success": true,
  "message": "Form retrieved successfully.",
  "data": { "id": 101, "title": "Beach Cleanup Volunteers" },
  "meta": { "total": 5, "page": 1, "perPage": 10, "pages": 1 }
}
```

`meta` appears on lists. Error:

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request contains invalid or missing fields.",
    "details": [
      { "field": "capacity", "message": "Input should be a valid integer" },
      { "field": "ownerId", "message": "This field is not allowed." }
    ]
  }
}
```

---

## 4. Error codes

| HTTP | Code | When |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Missing, wrong-type or unknown fields, invalid JSON, bad query parameters, wrong answers to a form |
| 400 | `INVALID_CODE` | Telegram verification code is wrong or expired |
| 400 | `WRONG_ACCOUNT_TYPE` | A volunteer account tries to accept an organization invitation |
| 401 | `UNAUTHORIZED` | Token missing, badly formatted or invalid |
| 401 | `INVALID_CREDENTIALS` | Wrong username or password |
| 403 | `NOT_VERIFIED` | Telegram verification not done yet |
| 403 | `FORBIDDEN` | Your role inside the organization doesn't allow this |
| 403 | `SUSPENDED` | The account was suspended by an admin |
| 404 | `NOT_FOUND` | It doesn't exist, or it belongs to another organization |
| 404 / 410 | `INVALID_INVITATION` | Invitation link unknown, used, revoked or expired |
| 405 | `METHOD_NOT_ALLOWED` | e.g. `PATCH /api/v1/forms/101` |
| 409 | `CONFLICT` | Same form title already used in this organization, or the action doesn't fit the current state |
| 409 | `ALREADY_APPLIED` / `FORM_CLOSED` / `FORM_FULL` | Application rules |
| 409 | `DUPLICATE_TELEGRAM` | Telegram account already linked to another beav account |
| 429 | `TOO_MANY_ATTEMPTS` | 5 failed logins for the same account within 15 minutes |
| 500 | `INTERNAL_ERROR` | Unexpected server error (details are logged, never sent to the client) |

---

## 5. The Form resource

```json
{
  "id": 101,
  "org_id": 1,
  "org_name": "Green Baku",
  "title": "Beach Cleanup Volunteers",
  "description": "Help us clean Bilgah beach before winter.",
  "location": "Baku",
  "event_date": "2026-12-05",
  "capacity": 40,
  "status": "published",
  "tags": ["environment", "outdoors"],
  "questions": [
    { "id": "q1", "label": "Full name", "type": "short_text", "required": true, "options": [] },
    { "id": "q3", "label": "Do you have a car?", "type": "yes_no", "required": false, "options": [] }
  ],
  "taken": 0,
  "spots_left": 40,
  "created_at": "2026-11-01T10:00:00Z",
  "updated_at": "2026-11-01T10:00:00Z"
}
```

| Field | Set by | Notes |
|---|---|---|
| `id`, `org_id`, `created_at`, `updated_at` | server | Sending them in a body gives "This field is not allowed." |
| `status` | client | `draft` (default), `published`, `closed` |
| `taken`, `spots_left` | server | Pending + accepted applications take a spot. When full, new applicants are waitlisted. |

Question types: `text` (prototype name, stored as `short_text`), `short_text`, `long_text`,
`single_choice`, `multi_choice`, `yes_no`, `number`. Questions without an `id` get `q1`, `q2`, ...

---

## 6. Validation rules

Same as the prototype, plus beav's extra fields:

| Field | Rule |
|---|---|
| `title` | required, text, 3-100 characters, unique per organization (ignoring capital letters) → else `409` |
| `description` | optional text, up to 3000 characters |
| `location` | optional text, up to 120 characters |
| `eventDate` / `event_date` | optional, date `YYYY-MM-DD` (both spellings accepted) |
| `capacity` | optional, **integer** (`"30"` as text is rejected), 1-10000 |
| `status` | `draft`, `published` or `closed` |
| `questions` | **at least 1**, at most 50; each needs a `label`; choice questions need 2+ `options` |
| `tags` | up to 12 short words |
| anything else | rejected: "This field is not allowed." |

`PUT` replaces the whole form, so it uses exactly the same rules as create. If `status` is left out,
the form keeps its current status. Closed forms can only be changed by also reopening them (`status`).

List endpoints accept `page` (from 1) and `perPage` (1-100). `perPage=500` → `400 VALIDATION_ERROR`.

---

## 7. Endpoints

All paths start with `/api/v1`. Full details, with "Try it out", are at `/docs`.

### Prototype resource: forms

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/organizations/{org_id}/forms` | members, admin | List an organization's forms. `page`, `perPage`, `status` |
| GET | `/admin/forms` | admin | Every form on the platform. `page`, `perPage`, `status` |
| GET | `/forms` | verified users | Browse **published** forms. `q`, `tag`, `org_id`, `page`, `perPage` |
| GET | `/forms/{id}` | verified users | One form (drafts only for its organization/admin) |
| POST | `/organizations/{org_id}/forms` | owner, manager, admin | Create → `201` |
| PUT | `/forms/{id}` | owner, manager, admin | Replace a form |
| POST | `/forms/{id}/publish`, `/forms/{id}/close` | owner, manager, admin | Change status (applicants are notified) |
| DELETE | `/forms/{id}` | owner, manager, admin | Delete (`409` if it has applications: close it instead) |
| GET | `/greeting` | anyone | HTML greeting page |

Example: create a form as User A (the prototype's request body works unchanged):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/organizations/1/forms \
  -H "Authorization: Bearer user-a-token" -H "Content-Type: application/json" \
  -d '{"title":"Park Cleanup Day","eventDate":"2026-12-20","capacity":30,"status":"published",
       "questions":[{"label":"Full name","type":"text","required":true}]}'
```

### Accounts and profile

| Method | Path | What |
|---|---|---|
| POST | `/auth/register` | `{username, display_name, password, account_type: volunteer|organization}` → token + Telegram code |
| POST | `/auth/login` | `{username, password}` → token |
| POST | `/auth/logout` | End this session |
| GET | `/auth/me` | Your account |
| GET | `/auth/telegram` | Verification status, code and bot link |
| POST | `/auth/telegram/dev-verify` | DEV_MODE only: `{telegram_id}` simulates the bot |
| PATCH | `/me` | Update `display_name`, `bio`, `city`, `interests`, `skills` |
| POST | `/me/password` | Change password |
| DELETE | `/me` | Delete your account and data |

### Applications (volunteers and reviewers)

| Method | Path | What |
|---|---|---|
| POST | `/forms/{id}/submissions` | Apply: `{answers: {q1: "...", q2: true}}` → `201` (`waitlisted` if full) |
| PUT | `/submissions/{id}` | Edit your answers while the form is open |
| POST | `/submissions/{id}/withdraw` | Withdraw |
| GET | `/me/submissions`, `/me/history` | Your applications, upcoming and past events |
| GET | `/forms/{id}/submissions` | Organization: list applications (`status` filter) |
| PATCH | `/submissions/{id}` | Organization: `{status: accepted|waitlisted|rejected|pending, note}` (volunteer is notified) |

### Organizations, members and invitations

| Method | Path | What |
|---|---|---|
| GET / POST | `/organizations` | Your organizations / create one (organization accounts) |
| GET / PUT / DELETE | `/organizations/{id}` | View / edit / delete (owner) |
| GET | `/organizations/{id}/members` | Members and roles |
| PATCH / DELETE | `/organizations/{id}/members/{membership_id}` | Change role / remove (owner), or leave |
| GET / POST | `/organizations/{id}/invitations` | List / create a link `{role: manager|reviewer}` |
| DELETE | `/organizations/{id}/invitations/{invitation_id}` | Revoke |
| GET | `/invitations/{token}` | Public: which organization and role |
| POST | `/invitations/{token}/accept`, `/decline` | Accept or decline |

### Groups

| Method | Path | What |
|---|---|---|
| GET | `/groups` | Discover (`q`, `joined`, `page`, `perPage`) |
| GET | `/groups/{id}`, `/me/groups` | One group, your groups |
| POST | `/organizations/{id}/groups` | Create (owner, manager) |
| PUT / DELETE | `/groups/{id}` | Edit / delete |
| POST | `/groups/{id}/join`, `/groups/{id}/leave` | Join / leave |
| GET / POST | `/groups/{id}/messages` | Read / write messages (members only) |

### Analytics, AI, notifications, admin

| Method | Path | What |
|---|---|---|
| GET | `/organizations/{id}/analytics` | Dashboard numbers (aggregated only) |
| GET | `/forms/{id}/analytics` | Answer statistics for one form |
| GET | `/me/recommendations` | AI recommendations for volunteers |
| POST / GET | `/forms/{id}/ai-summary` | Generate / read the latest AI summary |
| GET | `/forms/{id}/ai-summary.pdf` | Download it as PDF |
| POST | `/organizations/{id}/forms/ai-draft` | AI form builder: questionnaire in, draft form out (not saved). Owner, manager. See below |
| GET | `/notifications` | Your notifications (`unread`, `limit`) |
| POST | `/notifications/{id}/read`, `/notifications/read-all` | Mark as read |
| POST | `/reports` | Report a message, group, form or user |
| GET | `/admin/overview`, `/admin/events`, `/admin/users`, `/admin/reports` | Admin views |
| POST | `/admin/users/{id}/suspend`, `/unsuspend`, `/admin/reports/{id}/resolve` | Admin actions |
| GET | `/health` | `{"status": "ok", "database": "ok"}` |

---

#### AI form builder

`POST /api/v1/organizations/{id}/forms/ai-draft` turns a short questionnaire into a **draft** form.
Nothing is saved. Edit the draft, then save it with the normal `POST /organizations/{id}/forms`.
Same permission as creating a form (owner or manager, or platform admin).

Request:

```json
{
  "topic": "Beach cleanup on Saturday morning",
  "goal": "Know how many people can come and what they can bring",
  "info_needed": ["full name", "t-shirt size"],
  "open_ended": "some",
  "choice_questions": [{ "label": "Which shift can you join?", "options": ["Morning", "Afternoon"] }]
}
```

`topic` is required (3-300 characters). `open_ended` is `none`, `some` (default) or `many`.
Unknown fields are rejected (400).

Response (200): `data.provider` is `claude` or `local`, and `data.draft` has `title`, `description`, `tags`
and `questions`, in the same shape as a form body. The answer from the AI is checked with the same
rules as a hand-made form. If it is invalid, or the AI fails, the built-in local template is used.
Questions that ask for email, phone, ID numbers, card numbers or home address are removed.
Each person can make 20 drafts per hour (429 `TOO_MANY_ATTEMPTS` after that).

## 8. Demo data

`python -m app.seed --reset` creates it. Password for every account: `beav1234`.

| Form | Organization | Status | From |
|---|---|---|---|
| 101 Beach Cleanup Volunteers | Green Baku (User A) | published | prototype |
| 102 Tree Planting Day | Green Baku (User A) | draft | prototype |
| 103 Food Bank Helpers | Help Ganja (User B) | published | prototype |
| 104 Animal Shelter Weekend | Help Ganja (User B) | published | prototype |
| 105 Marathon Water Station | Help Ganja (User B) | closed | prototype |
| 106 Caspian Beach Cleanup | Green Baku | published, 3 applications | beav |
| 107 Autumn Park Cleanup | Green Baku | closed, past event | beav |
| 108 Recycling Workshop for Kids | Green Baku | draft | beav |
| 109 Weekend Dog Walkers | Paws Shelter | published | beav |
| 999 | | does **not** exist (404 demo) | prototype |

Accounts: `greenbaku`, `helpganja`, `pawshelter`, `reviewer_lala` (organizations), `vol_aylin`,
`vol_murad`, `vol_sara` (volunteers), `vol_new` (not verified), `admin`.

---

## 9. What changed since the prototype

| Prototype | beav |
|---|---|
| Data in a Python dict, reset on restart | SQLAlchemy database (SQLite or PostgreSQL) |
| 3 fixed tokens | Real accounts + Telegram verification; the 3 tokens still work in DEV_MODE |
| Form owned by a user (`ownerId`) | Form owned by an organization (`org_id`) with roles |
| `GET/POST /forms` for owners | `GET/POST /organizations/{org_id}/forms`; `GET /forms` now browses published forms for volunteers; `GET /admin/forms` for the admin |
| ids like `form_101` | numeric ids (`101`), same numbers |
| camelCase fields | snake_case in responses; `eventDate` still accepted in requests |
| `meta: {total, page, perPage}` | same, plus `pages` |
| Question types `text`, `yes_no`, `number` | same, plus long text and choice questions |
| — | applications, groups, analytics, AI, notifications, invitations, admin, monitoring |
