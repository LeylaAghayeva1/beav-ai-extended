"""Demo data so the app is not empty.

    python -m app.seed           # adds demo data if the database is empty
    python -m app.seed --reset   # deletes everything and starts again

All demo accounts use the password: beav1234
In DEV_MODE the prototype tokens also work: user-a-token (greenbaku),
user-b-token (helpganja) and admin-token (admin).
"""
import sys
from datetime import date, timedelta

from sqlalchemy import text

from .data import MOCK_FORMS
from .database import Base, SessionLocal, engine, init_db, utcnow
from .models import (Form, Group, GroupMember, Membership, Message, Notification, Organization, SecurityEvent,
                     Submission, User)
from .security import hash_password

DEMO_PASSWORD = "beav1234"


def _user(db, username, name, kind, tg=None, **extra):
    u = User(username=username, display_name=name, password_hash=hash_password(DEMO_PASSWORD), account_type=kind,
             telegram_id=tg, telegram_username=username if tg else None, verified_at=utcnow() if tg else None,
             interests=extra.pop("interests", []), skills=extra.pop("skills", []), **extra)
    db.add(u)
    db.flush()
    return u


def seed(reset: bool = False) -> None:
    if reset:
        Base.metadata.drop_all(bind=engine)
    init_db()
    with SessionLocal() as db:
        if db.query(User).first():
            print("Database already has data. Use --reset to start over.")
            return
        today = date.today()

        admin = _user(db, "admin", "beav Admin", "organization", tg="900000001", is_platform_admin=True)
        green = _user(db, "greenbaku", "Green Baku Team", "organization", tg="900000002")
        paws = _user(db, "pawshelter", "Paws Shelter", "organization", tg="900000003")
        ganja = _user(db, "helpganja", "Help Ganja Team", "organization", tg="900000005")  
        reviewer = _user(db, "reviewer_lala", "Lala (reviewer)", "organization", tg="900000004")
        aylin = _user(db, "vol_aylin", "Aylin K.", "volunteer", tg="900000011", city="Baku",
                      bio="Student, loves the sea and being outside.",
                      interests=["environment", "outdoors", "animals"], skills=["photography", "english"])
        murad = _user(db, "vol_murad", "Murad T.", "volunteer", tg="900000012", city="Baku",
                      bio="Software engineering student.", interests=["education", "environment", "tech"],
                      skills=["teaching", "python", "english"])
        sara = _user(db, "vol_sara", "Sara M.", "volunteer", tg="900000013", city="Sumqayit",
                     interests=["animals", "community"], skills=["first aid", "driving"])
        _user(db, "vol_new", "New Volunteer", "volunteer")  

        g_org = Organization(name="Green Baku", owner_id=green.id,
                             description="Clean beaches, more trees, less plastic in Baku.")
        p_org = Organization(name="Paws Shelter", owner_id=paws.id,
                             description="A small shelter that finds homes for street dogs and cats.")
        h_org = Organization(name="Help Ganja", owner_id=ganja.id,
                             description="Neighbours helping neighbours in Ganja: food boxes, animals, city events.")
        db.add_all([g_org, p_org, h_org])
        db.flush()
        db.add_all([Membership(org_id=g_org.id, user_id=green.id, role="owner"),
                    Membership(org_id=g_org.id, user_id=reviewer.id, role="reviewer"),
                    Membership(org_id=p_org.id, user_id=paws.id, role="owner"),
                    Membership(org_id=h_org.id, user_id=ganja.id, role="owner")])

        orgs = {o.name: o for o in (g_org, p_org, h_org)}
        for m in MOCK_FORMS:
            o = orgs[m["org"]]
            db.add(Form(created_by=o.owner_id, org_id=o.id, updated_at=m["created_at"],
                        **{k: v for k, v in m.items() if k != "org"}))
        db.flush()

        shift_q = {"id": "shift", "label": "Which shift suits you?", "type": "single_choice", "required": True,
                   "options": ["Morning (9-12)", "Afternoon (13-16)", "Whole day"]}
        beach = Form(id=106, org_id=g_org.id, created_by=green.id, title="Caspian Beach Cleanup", status="published",
                     description="Join us to clean the Shikhov beach. Gloves and bags are provided.",
                     location="Shikhov beach, Baku", event_date=today + timedelta(days=12), capacity=30,
                     tags=["environment", "outdoors"],
                     questions=[shift_q,
                                {"id": "tshirt", "label": "T-shirt size", "type": "single_choice", "required": True,
                                 "options": ["S", "M", "L", "XL"]},
                                {"id": "car", "label": "Can you bring a car?", "type": "yes_no"},
                                {"id": "why", "label": "Why do you want to join?", "type": "long_text"}])
        past = Form(id=107, org_id=g_org.id, created_by=green.id, title="Autumn Park Cleanup", status="closed",
                    description="Our autumn cleanup in the boulevard park.", location="Baku boulevard",
                    event_date=today - timedelta(days=20), capacity=20, tags=["environment", "outdoors"],
                    questions=[shift_q])
        workshop = Form(id=108, org_id=g_org.id, created_by=green.id, title="Recycling Workshop for Kids", status="draft",
                        description="Teach children how to sort waste.", location="School #20, Baku",
                        event_date=today + timedelta(days=40), capacity=10, tags=["education", "environment"],
                        questions=[{"id": "exp", "label": "Have you worked with children?", "type": "yes_no",
                                    "required": True}])
        dogs = Form(id=109, org_id=p_org.id, created_by=paws.id, title="Weekend Dog Walkers", status="published",
                    description="Walk our dogs on Saturdays and Sundays. Training is given on the first day.",
                    location="Paws Shelter, Sumqayit", event_date=today + timedelta(days=5), capacity=8,
                    tags=["animals", "community"],
                    questions=[{"id": "days", "label": "Which days can you come?", "type": "multi_choice",
                                "required": True, "options": ["Saturday", "Sunday"]},
                               {"id": "pets", "label": "Tell us about your experience with pets", "type": "long_text"}])
        db.add_all([beach, past, workshop, dogs])
        db.flush()

        ago = lambda d: utcnow() - timedelta(days=d) 
        db.add_all([
            Submission(created_at=ago(3), form_id=beach.id, volunteer_id=aylin.id, status="accepted",
                       answers={"shift": "Morning (9-12)", "tshirt": "M", "car": False,
                                "why": "I love the sea and want to keep the beach clean for everyone."}),
            Submission(created_at=ago(2), form_id=beach.id, volunteer_id=murad.id, status="pending",
                       answers={"shift": "Whole day", "tshirt": "L", "car": True,
                                "why": "I want to help the environment and meet new people."}),
            Submission(created_at=ago(1), form_id=beach.id, volunteer_id=sara.id, status="pending",
                       answers={"shift": "Morning (9-12)", "tshirt": "S", "car": True,
                                "why": "Clean beach for the animals and the sea birds."}),
            Submission(created_at=ago(24), form_id=past.id, volunteer_id=aylin.id, status="accepted", answers={"shift": "Whole day"}),
            Submission(created_at=ago(23), form_id=past.id, volunteer_id=murad.id, status="accepted", answers={"shift": "Morning (9-12)"}),
            Submission(created_at=ago(6), form_id=dogs.id, volunteer_id=sara.id, status="accepted",
                       answers={"days": ["Saturday", "Sunday"], "pets": "I have two dogs at home."}),
        ])

        crew = Group(org_id=g_org.id, name="Beach Cleanup Crew", tags=["environment", "outdoors"],
                     description="Plan cleanups, share photos and carpool to the beach.")
        garden = Group(org_id=g_org.id, name="Urban Gardeners", tags=["environment", "community"],
                       description="People who plant and care for trees in the city.")
        pawsg = Group(org_id=p_org.id, name="Paws Friends", tags=["animals"],
                      description="Dog walkers and cat lovers helping the shelter.")
        db.add_all([crew, garden, pawsg])
        db.flush()
        db.add_all([GroupMember(group_id=crew.id, user_id=aylin.id), GroupMember(group_id=crew.id, user_id=murad.id),
                    GroupMember(group_id=pawsg.id, user_id=sara.id)])
        db.add_all([
            Message(group_id=crew.id, user_id=green.id, body="Welcome to the crew! Next cleanup is on the 12th."),
            Message(group_id=crew.id, user_id=aylin.id, body="Can't wait! I'll bring my camera for photos."),
            Message(group_id=crew.id, user_id=murad.id, body="I have a car, 3 free seats from 28 May metro."),
        ])
        db.add_all([
            Notification(user_id=aylin.id, kind="application_status", link=f"/forms/{beach.id}",
                         title='Your application to "Caspian Beach Cleanup" was accepted 🎉'),
            Notification(user_id=sara.id, kind="application_status", link=f"/forms/{dogs.id}",
                         title='Your application to "Weekend Dog Walkers" was accepted 🎉'),
            SecurityEvent(level="INFO", kind="seed", message="Demo data created."),
        ])
        db.commit()
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT setval(pg_get_serial_sequence('forms', 'id'), (SELECT MAX(id) FROM forms))"))
            db.commit()
        print(f"Demo data created. Log in with any demo user, password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
