import { Link } from 'react-router-dom'

export default function Landing() {
  return (
    <>
      <section className="hero">
        <div>
          <p className="muted" style={{ fontWeight: 800, letterSpacing: '.08em', textTransform: 'uppercase', fontSize: '.8rem' }}>
            Volunteer together
          </p>
          <h1>Busy as a beaver,<br />for the things that matter.</h1>
          <p className="muted" style={{ fontSize: '1.1rem', maxWidth: 480 }}>
            beav brings organizations and volunteers into one calm place. Organizations publish registration
            forms and see clear stats. Volunteers find opportunities, apply in a minute and join community groups.
          </p>
          <div className="row" style={{ marginTop: 20 }}>
            <Link to="/register?type=volunteer" className="btn btn-primary">I want to volunteer</Link>
            <Link to="/register?type=organization" className="btn">I represent an organization</Link>
          </div>
          <p className="small muted" style={{ marginTop: 14 }}>Accounts are verified with our Telegram bot, one Telegram account per person.</p>
        </div>
        <img src="/beav.png" alt="beav, a friendly beaver waving" />
      </section>

      <section className="features">
        {[
          ['Forms in minutes', 'Create, publish, edit and close registration forms with the questions you need.'],
          ['Apply and track', 'Volunteers browse opportunities, apply, and follow every application in one place.'],
          ['Community groups', 'Join groups around causes you care about and talk with other members.'],
          ['Clear analytics', 'Registrations, trends and answers at a glance, plus an AI summary you can export as PDF.'],
        ].map(([t, d]) => (
          <div className="card flat" key={t}><h3>{t}</h3><p className="muted small" style={{ margin: 0 }}>{d}</p></div>
        ))}
      </section>
    </>
  )
}
