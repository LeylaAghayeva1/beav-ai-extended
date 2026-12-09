"""
The prototype's mock forms, now stored in the database by app/seed.py.

Ported from our Assignment 2 API prototype (api-prototype/beav-api/app/data.py),
written by Leyla Aghayeva. Same ids, titles, dates and questions, so the
Postman collection and the old demo still make sense:

  user-a (greenbaku, "Green Baku") owns: 101, 102
  user-b (helpganja, "Help Ganja") owns: 103, 104, 105
  form 999 does NOT exist, use it to demo 404 Not Found.

Differences from the prototype: forms belong to an organization ("org")
instead of a user, the prototype's "text" question type is called
"short_text", and every question has an id (q1, q2, ...).
New forms get ids from 106 upward, like next_form_id() in the prototype.
"""
from datetime import date, datetime

MOCK_FORMS = [
    {
        "id": 101,
        "org": "Green Baku",
        "title": "Beach Cleanup Volunteers",
        "description": "Help us clean Bilgah beach before winter.",
        "location": "Baku",
        "event_date": date(2026, 12, 5),
        "capacity": 40,
        "status": "published",
        "tags": ["environment", "outdoors"],
        "questions": [
            {"id": "q1", "label": "Full name", "type": "short_text", "required": True, "options": []},
            {"id": "q2", "label": "Phone number", "type": "short_text", "required": True, "options": []},
            {"id": "q3", "label": "Do you have a car?", "type": "yes_no", "required": False, "options": []},
        ],
        "created_at": datetime(2026, 11, 1, 10, 0),
    },
    {
        "id": 102,
        "org": "Green Baku",
        "title": "Tree Planting Day",
        "description": "Plant 500 trees in Sumgait park.",
        "location": "Sumgait",
        "event_date": date(2027, 3, 21),
        "capacity": 100,
        "status": "draft",
        "tags": ["environment", "community"],
        "questions": [
            {"id": "q1", "label": "Full name", "type": "short_text", "required": True, "options": []},
            {"id": "q2", "label": "T-shirt size", "type": "short_text", "required": False, "options": []},
        ],
        "created_at": datetime(2026, 11, 3, 9, 30),
    },
    {
        "id": 103,
        "org": "Help Ganja",
        "title": "Food Bank Helpers",
        "description": "Pack and deliver food boxes to families.",
        "location": "Ganja",
        "event_date": date(2026, 12, 12),
        "capacity": 25,
        "status": "published",
        "tags": ["community", "food"],
        "questions": [
            {"id": "q1", "label": "Full name", "type": "short_text", "required": True, "options": []},
            {"id": "q2", "label": "Available on weekends?", "type": "yes_no", "required": True, "options": []},
        ],
        "created_at": datetime(2026, 11, 5, 14, 0),
    },
    {
        "id": 104,
        "org": "Help Ganja",
        "title": "Animal Shelter Weekend",
        "description": "Walk dogs and clean the shelter.",
        "location": "Ganja",
        "event_date": date(2026, 12, 19),
        "capacity": 15,
        "status": "published",
        "tags": ["animals"],
        "questions": [
            {"id": "q1", "label": "Full name", "type": "short_text", "required": True, "options": []},
            {"id": "q2", "label": "Any allergies to animals?", "type": "yes_no", "required": True, "options": []},
        ],
        "created_at": datetime(2026, 11, 6, 11, 15),
    },
    {
        "id": 105,
        "org": "Help Ganja",
        "title": "Marathon Water Station",
        "description": "Hand out water at the city marathon.",
        "location": "Ganja",
        "event_date": date(2026, 10, 10),
        "capacity": 30,
        "status": "closed",
        "tags": ["sports", "community"],
        "questions": [
            {"id": "q1", "label": "Full name", "type": "short_text", "required": True, "options": []},
        ],
        "created_at": datetime(2026, 9, 20, 8, 0),
    },
]

FIRST_NEW_FORM_ID = 106
