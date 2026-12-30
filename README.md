# BoardBuddy (milestone 1)
Python 3.10+. FastAPI + SQLAlchemy, plain HTML/JS front end (not yet React/TypeScript).

    pip install -r requirements.txt
    export STUDENT_PASSWORD=... GUARDIAN_PASSWORD=...
    uvicorn main:app --host 127.0.0.1 --port 8000      # open http://localhost:8000
    python test.py

Passwords are set on first start only. Run one worker process.
- Database: SQLite by default. PostgreSQL: DATABASE_URL=postgresql+psycopg://user:pass@host/db
- Telegram: create a bot with @BotFather, send it a message, set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
- Email: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, GUARDIAN_EMAIL.
- Deploy behind HTTPS and set SECURE_COOKIE=1. Keep the database on persistent storage.

## Sources (accessed 30 Dec 2026, session 2026-27)
- CBSE Academic, sample papers and marking schemes (official): https://cbseacademic.nic.in/SQP_CLASSX_2026-27.html
- Exam dates: released by CBSE on 6 Nov 2026 as reported by secondary sites; confirm against the date sheet on https://www.cbse.gov.in/
- Chapter lists: from general knowledge of NCERT books, UNVERIFIED. Check against the CBSE syllabus. Edit content.json.

## Checklist
Done: logins and roles, both dashboards, chapter tracking, 1/3/7/14-day revision, session log, manual paper scores, official links, alert queue.
Not done: notes and question bank, syllabus verification, Hindi chapters, PYQs, timed exam mode, planner, analytics, missed-target and overdue alerts, AI assistant, React front end.
