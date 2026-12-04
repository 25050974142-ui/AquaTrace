# AquaTrace Architecture and Production Rules

- Primary stack: Python 3.11+, Flask, Flask-SQLAlchemy, Flask-Migrate/Alembic,
  and PostgreSQL on Neon using its connection pooler.
- Production hosting targets the Alwaysdata Free Plan (256 MB RAM, 0.25 CPU).
  Gunicorn must use one `gevent` worker with 150 worker connections and
  `psycogreen` configured in `gunicorn.conf.py`.
- Never add a SQLite-specific check that rejects or raises an error for the
  PostgreSQL dialect. Database migrations and application paths must remain
  compatible with Neon PostgreSQL.
- Never delete or overwrite `gunicorn.conf.py` or `.env`.
- Do not add heavyweight image or machine-learning processing libraries to the
  backend (including OpenCV, TensorFlow, or large Pandas dependencies). Compress
  uploaded images in the browser with JavaScript Canvas before upload.
- Real-time endpoints must be gevent-friendly. Avoid blocking `time.sleep()`;
  use `gevent.sleep()` or lightweight JSON short polling every 15–20 seconds.
- Never hardcode credentials, create demo accounts, or add simulated-data
  generators to production code. Bootstrap the production administrator only
  from environment variables, and keep synthetic fixtures confined to tests.
