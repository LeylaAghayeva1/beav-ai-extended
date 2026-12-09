"""End-to-end API tests. Run:  cd backend && .venv/bin/pytest -q

Seed ids: orgs 1=Green Baku, 2=Paws Shelter, 3=Help Ganja.
Prototype mock forms: 101 (Green Baku, published), 102 (Green Baku, draft), 103-104 (Help Ganja, published),
105 (Help Ganja, closed). beav demo forms: 106=Caspian Beach (published, 3 applications), 107=Autumn (closed),
108=Workshop (draft), 109=Dogs (Paws Shelter, published). Groups 1=Crew, 2=Gardeners, 3=Paws Friends.
"""
from app.models import SecurityEvent
from app.database import SessionLocal

from .conftest import login

API = "/api/v1"


def events(kind):
    with SessionLocal() as db:
        return db.query(SecurityEvent).filter(SecurityEvent.kind == kind).count()



def test_register_verify_and_duplicate_telegram(client):
    r = client.post(f"{API}/auth/register", json={"username": "newbie", "display_name": "New Bie",
                                                  "password": "password1", "account_type": "volunteer"})
    assert r.status_code == 201
    body = r.json()["data"]
    h = {"Authorization": f"Bearer {body['token']}"}
    assert body["verification"]["code"] and "t.me" in body["verification"]["bot_link"]

    assert client.get(f"{API}/forms", headers=h).json()["error"]["code"] == "NOT_VERIFIED"

    r = client.post(f"{API}/auth/telegram/dev-verify", headers=h, json={"telegram_id": "900000011"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "DUPLICATE_TELEGRAM"
    assert events("duplicate_registration") == 1

    r = client.post(f"{API}/auth/telegram/dev-verify", headers=h, json={"telegram_id": "123456789"})
    assert r.status_code == 200 and r.json()["data"]["is_verified"]
    assert client.get(f"{API}/forms", headers=h).status_code == 200


def test_register_validation_and_taken_username(client):
    r = client.post(f"{API}/auth/register", json={"username": "x", "display_name": "A", "password": "1",
                                                  "account_type": "boss"})
    assert r.status_code == 400 and len(r.json()["error"]["details"]) >= 3
    r = client.post(f"{API}/auth/register", json={"username": "VOL_AYLIN", "display_name": "Copy",
                                                  "password": "password1", "account_type": "volunteer"})
    assert r.status_code == 409


def test_failed_logins_alert_and_lock(client):
    for _ in range(5):
        r = client.post(f"{API}/auth/login", json={"username": "vol_aylin", "password": "wrong"})
        assert r.status_code == 401
    assert events("failed_logins") == 1
    r = client.post(f"{API}/auth/login", json={"username": "vol_aylin", "password": "beav1234"})
    assert r.status_code == 429
    from app.monitoring import failed_logins
    failed_logins.reset()
    h = login(client, "vol_aylin")
    titles = [n["title"] for n in client.get(f"{API}/notifications", headers=h).json()["data"]]
    assert "Multiple failed login attempts" in titles


def test_no_token_and_bad_token(client):
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_profile_update(client):
    h = login(client, "vol_murad")
    r = client.patch(f"{API}/me", headers=h, json={"city": "Ganja", "interests": ["Art", "art", " music "]})
    assert r.status_code == 200
    assert r.json()["data"]["interests"] == ["art", "music"]
    assert client.patch(f"{API}/me", headers=h, json={"role": "admin"}).status_code == 400


def test_form_lifecycle_and_permissions(client):
    owner = login(client, "greenbaku")
    form = {"title": "River Cleanup", "location": "Kura river", "capacity": 1, "tags": ["Environment"],
            "questions": [{"id": "q1", "label": "Shift", "type": "single_choice", "required": True,
                           "options": ["AM", "PM"]}]}
    r = client.post(f"{API}/organizations/1/forms", headers=owner, json=form)
    assert r.status_code == 201 and r.json()["data"]["status"] == "draft"
    fid = r.json()["data"]["id"]

    vol = login(client, "vol_aylin")
    assert client.get(f"{API}/forms/{fid}", headers=vol).status_code == 404

    assert client.post(f"{API}/forms/{fid}/publish", headers=login(client, "reviewer_lala")).status_code == 403
    assert client.post(f"{API}/forms/{fid}/publish", headers=login(client, "pawshelter")).status_code == 404

    assert client.post(f"{API}/forms/{fid}/publish", headers=owner).status_code == 200
    assert client.get(f"{API}/forms/{fid}", headers=vol).status_code == 200

    assert client.post(f"{API}/forms/{fid}/submissions", headers=vol,
                       json={"answers": {"q1": "AM"}}).json()["data"]["status"] == "pending"
    r = client.post(f"{API}/forms/{fid}/submissions", headers=login(client, "vol_murad"), json={"answers": {"q1": "PM"}})
    assert r.json()["data"]["status"] == "waitlisted"

    form["description"] = "New meeting point"
    assert client.put(f"{API}/forms/{fid}", headers=owner, json=form).status_code == 200
    kinds = [n["kind"] for n in client.get(f"{API}/notifications", headers=vol).json()["data"]]
    assert "form_updated" in kinds

    assert client.post(f"{API}/forms/{fid}/close", headers=owner).status_code == 200
    r = client.post(f"{API}/forms/{fid}/submissions", headers=login(client, "vol_sara"), json={"answers": {"q1": "AM"}})
    assert r.status_code == 409 and r.json()["error"]["code"] == "FORM_CLOSED"
    assert client.delete(f"{API}/forms/{fid}", headers=owner).status_code == 409


def test_form_validation(client):
    owner = login(client, "greenbaku")
    bad = {"title": "Hi", "questions": [{"id": "a", "label": "Pick", "type": "single_choice", "options": ["one"]}]}
    r = client.post(f"{API}/organizations/1/forms", headers=owner, json=bad)
    assert r.status_code == 400
    r = client.post(f"{API}/organizations/1/forms", headers=owner, json={"title": "No questions"})
    assert r.status_code == 400 and r.json()["error"]["details"][0]["field"] == "questions"
    r = client.post(f"{API}/organizations", headers=login(client, "vol_aylin"), json={"name": "Mine"})
    assert r.status_code == 403


def test_apply_review_and_notify(client):
    vol = login(client, "vol_murad")
    r = client.get(f"{API}/forms", headers=vol, params={"tag": "animals"})
    assert {f["title"] for f in r.json()["data"]} == {"Weekend Dog Walkers", "Animal Shelter Weekend"}

    r = client.post(f"{API}/forms/109/submissions", headers=vol, json={"answers": {"days": ["Monday"]}})
    assert r.status_code == 400
    r = client.post(f"{API}/forms/109/submissions", headers=vol, json={"answers": {"days": ["Sunday"], "pets": "Cat"}})
    assert r.status_code == 201
    sid = r.json()["data"]["id"]
    assert client.post(f"{API}/forms/109/submissions", headers=vol,
                       json={"answers": {"days": ["Sunday"]}}).json()["error"]["code"] == "ALREADY_APPLIED"

    owner = login(client, "pawshelter")
    subs = client.get(f"{API}/forms/109/submissions", headers=owner).json()["data"]
    assert all("telegram_id" not in s["applicant"] for s in subs)
    r = client.patch(f"{API}/submissions/{sid}", headers=owner, json={"status": "accepted", "note": "See you!"})
    assert r.status_code == 200
    notes = client.get(f"{API}/notifications", headers=vol).json()
    assert notes["meta"]["unread"] >= 1 and "accepted" in notes["data"][0]["title"]

    assert client.get(f"{API}/forms/109/submissions", headers=login(client, "greenbaku")).status_code == 404
    assert client.post(f"{API}/forms/106/submissions", headers=owner, json={"answers": {}}).status_code == 403


def test_submission_error_alert(client):
    vol = login(client, "vol_sara")
    for _ in range(5):
        client.post(f"{API}/forms/103/submissions", headers=vol, json={"answers": {}})
    assert events("submission_errors") == 1


def test_groups_join_and_chat(client):
    vol = login(client, "vol_sara")
    assert client.get(f"{API}/groups/1/messages", headers=vol).status_code == 404
    assert client.post(f"{API}/groups/1/join", headers=vol).status_code == 200
    msgs = client.get(f"{API}/groups/1/messages", headers=vol).json()["data"]
    assert len(msgs) == 3
    assert client.post(f"{API}/groups/1/messages", headers=vol, json={"body": "Hi all!"}).status_code == 201
    titles = [n["title"] for n in client.get(f"{API}/notifications", headers=login(client, "vol_aylin")).json()["data"]]
    assert "New messages in Beach Cleanup Crew" in titles
    assert client.post(f"{API}/groups/1/join", headers=vol).status_code == 409
    owner = login(client, "greenbaku")
    assert client.post(f"{API}/organizations/1/groups", headers=owner, json={"name": "Night Owls"}).status_code == 201
    assert client.delete(f"{API}/groups/3", headers=owner).status_code == 404


def test_invitation_flow(client):
    owner = login(client, "greenbaku")
    inv = client.post(f"{API}/organizations/1/invitations", headers=owner, json={"role": "manager"}).json()["data"]
    token = inv["link"].rsplit("/", 1)[1]
    assert client.get(f"{API}/invitations/{token}").json()["data"]["organization"]["name"] == "Green Baku"
    assert client.post(f"{API}/organizations/1/invitations", headers=login(client, "reviewer_lala"),
                       json={"role": "manager"}).status_code == 403
    assert client.post(f"{API}/invitations/{token}/accept", headers=login(client, "vol_aylin")).status_code == 400

    paws = login(client, "pawshelter")
    r = client.post(f"{API}/invitations/{token}/accept", headers=paws)
    assert r.status_code == 200
    orgs = client.get(f"{API}/organizations", headers=paws).json()["data"]
    assert {o["name"]: o["my_role"] for o in orgs}["Green Baku"] == "manager"

    for _ in range(5):
        assert client.get(f"{API}/invitations/{token}").status_code in (404, 410)
    assert events("invalid_invitations") == 1


def test_analytics_history_ai_pdf(client):
    owner = login(client, "greenbaku")
    a = client.get(f"{API}/organizations/1/analytics", headers=owner).json()["data"]
    assert a["totals"]["applications"] == 5 and len(a["applications_per_day"]) == 30
    assert client.get(f"{API}/organizations/1/analytics", headers=login(client, "pawshelter")).status_code == 404

    vol = login(client, "vol_aylin")
    h = client.get(f"{API}/me/history", headers=vol).json()["data"]
    assert h["stats"]["events_attended"] == 1 and len(h["upcoming"]) == 1

    recs = client.get(f"{API}/me/recommendations", headers=vol).json()
    assert recs["meta"]["provider"] == "local" and recs["data"]
    assert all(not (i["type"] == "form" and i["id"] == 106) for i in recs["data"])

    assert client.get(f"{API}/forms/106/ai-summary.pdf", headers=owner).status_code == 404
    s = client.post(f"{API}/forms/106/ai-summary", headers=owner).json()["data"]
    assert s["applications"] == 3 and s["preferences"]
    pdf = client.get(f"{API}/forms/106/ai-summary.pdf", headers=owner)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert client.post(f"{API}/forms/106/ai-summary", headers=vol).status_code == 404


def test_admin_and_health(client):
    assert client.get(f"{API}/health").json()["data"]["status"] == "ok"
    vol = login(client, "vol_aylin")
    assert client.get(f"{API}/admin/overview", headers=vol).status_code == 404
    admin = login(client, "admin")
    assert client.get(f"{API}/admin/overview", headers=admin).json()["data"]["users"] == 9
    assert client.post(f"{API}/reports", headers=vol, json={"target_type": "message", "target_id": 1,
                                                            "reason": "Spam message"}).status_code == 201
    rep = client.get(f"{API}/admin/reports", headers=admin).json()["data"]
    assert len(rep) == 1
    assert client.post(f"{API}/admin/users/7/suspend", headers=admin).status_code == 200
    assert client.post(f"{API}/auth/login", json={"username": "vol_murad", "password": "beav1234"}).status_code == 403
    assert client.get(f"{API}/nope").json()["error"]["code"] == "NOT_FOUND"


def test_prototype_demo_tokens_and_401_messages(client):
    a = {"Authorization": "Bearer user-a-token"}
    r = client.get(f"{API}/organizations/1/forms", headers=a)
    assert r.status_code == 200 and {f["id"] for f in r.json()["data"]} >= {101, 102}
    r = client.get(f"{API}/forms")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer"
    assert "missing" in r.json()["error"]["message"]
    assert "format" in client.get(f"{API}/forms", headers={"Authorization": "user-a-token"}).json()["error"]["message"]
    assert client.get(f"{API}/forms", headers={"Authorization": "Bearer not-a-real-token"}).json()["error"]["message"] \
        == "Authentication token is invalid."


def test_prototype_form_rules(client):
    a = {"Authorization": "Bearer user-a-token"}
    b = {"Authorization": "Bearer user-b-token"}
    admin = {"Authorization": "Bearer admin-token"}
    body = {"title": "Park Cleanup Day", "description": "Collect litter in Ganjlik park.", "location": "Baku",
            "eventDate": "2026-12-20", "capacity": 30, "status": "published",
            "questions": [{"label": "Full name", "type": "text", "required": True},
                          {"label": "Do you have gloves?", "type": "yes_no"}]}
    r = client.post(f"{API}/organizations/1/forms", headers=a, json=body)
    assert r.status_code == 201
    form = r.json()["data"]
    assert form["status"] == "published" and form["event_date"] == "2026-12-20"
    assert [q["id"] for q in form["questions"]] == ["q1", "q2"] and form["questions"][0]["type"] == "short_text"

    dup = {**body, "title": "beach cleanup volunteers"}
    assert client.post(f"{API}/organizations/1/forms", headers=a, json=dup).json()["error"]["code"] == "CONFLICT"
    assert client.post(f"{API}/organizations/3/forms", headers=b, json=dup).status_code == 201

    for bad in ({**body, "capacity": "30"}, {**body, "capacity": 20000}, {**body, "status": "open"},
                {**body, "ownerId": "user-a"}, {**body, "title": "Hi"}):
        r = client.post(f"{API}/organizations/1/forms", headers=a, json=bad)
        assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post(f"{API}/organizations/1/forms", headers={**a, "Content-Type": "application/json"}, content="{bad json")
    assert r.json()["error"]["details"][0]["message"] == "The request body is not valid JSON."
    assert client.get(f"{API}/organizations/1/forms?perPage=500", headers=a).status_code == 400

    assert client.get(f"{API}/forms/102", headers=b).status_code == 404
    assert client.put(f"{API}/forms/101", headers=b, json=body).status_code == 404
    assert client.delete(f"{API}/forms/101", headers=b).status_code == 404
    assert client.get(f"{API}/organizations/1/forms", headers=b).status_code == 404

    r = client.get(f"{API}/admin/forms?page=1&perPage=2&status=published", headers=admin).json()
    assert len(r["data"]) == 2 and r["meta"]["perPage"] == 2 and r["meta"]["total"] >= 5
    assert client.put(f"{API}/forms/{form['id']}", headers=admin, json={**body, "title": "Park Cleanup (admin)"}).status_code == 200
    assert client.delete(f"{API}/forms/{form['id']}", headers=admin).status_code == 200
    assert client.get(f"{API}/forms/{form['id']}", headers=a).status_code == 404

    assert client.get(f"{API}/forms/999", headers=a).json()["error"]["message"] == "Form with id '999' was not found."
    assert client.patch(f"{API}/forms/101", headers=a, json={}).json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_greeting_page(client):
    r = client.get(f"{API}/greeting")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Nuray Aghayeva" in r.text and "user-a-token" in r.text
    assert client.get("/", follow_redirects=False).status_code == 307
