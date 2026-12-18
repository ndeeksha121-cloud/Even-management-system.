COLLEGE EVENT AND WORKSHOP REGISTRATION SYSTEM - how to run

Needs: Python 3.9+ and MySQL 8.0+ (the MySQL server must be running).

1. Unzip, then open a terminal inside the college_events_app folder.
2. pip install -r requirements.txt
3. python app.py            (type your MySQL root password; nothing shows while typing)
4. Open http://127.0.0.1:5000

The database is created automatically from college_event_system.sql on first run.
LOGINS (demo)
  Admin   : username  admin        password  admin123
  Student : USN (e.g. 1AB22CS001)  password  student123
  Students added by the admin get their USN in lowercase as the first password.
  Everyone can change their password from the Account page.
  An existing database is upgraded automatically (login tables are added; your data is kept).

The sidebar (admin) has "Reset to sample data" and "Delete all data" buttons.

DEMO SCRIPT (about 5 minutes; sign in as admin, click Reset to sample data first)
1. Dashboard      - max registrations, multi-event students, attendance %
2. Events         - create "Demo Day", dated TODAY, capacity 1; show coordinator dropdown
3. Registration   - register a student; register another -> "event is full" (trigger)
4. Attendance     - choose Demo Day, mark Present, Save
5. Certificates   - Issue certificates (stored procedure), View, Print
6. SQL Reports    - each query with its result, plus an Analysis report (findings + chart) you can print
7. Event Analysis - pick one event: KPIs, findings, suggested actions, charts, participant list, Print
   (open it from the sidebar or the Analysis link on the Events page; see ADDING THE LINKS below)
8. Constraint Tests - duplicate, cancelled, full, foreign key
9. Log out, sign in as a student (1AB22CS001 / student123): My dashboard, Browse events,
   register / cancel, view and print own certificate. A student cannot open admin pages.

ADDING THE LINKS (one line each, in your own templates)
  Sidebar (base layout):  <a href="{{ url_for('event_analysis') }}">Event Analysis</a>
  Events table row:       <a href="{{ url_for('event_analysis', event_id=e.event_id) }}">Analysis</a>
  The page itself works at /event-analysis even without these links.

VIVA NOTES
- Student and Event are many-to-many; Registration resolves it. UNIQUE(student_id,event_id)
  stops duplicates.
- 1NF: every column holds one value. 2NF: non-key columns depend on the whole key.
  3NF: no transitive dependency (coordinator details are stored once, not in event).
- Attendance and Certificate are 1:1 with Registration (reg_id is UNIQUE).
- The capacity trigger runs BEFORE INSERT only. When a cancelled registration is
  re-activated (an UPDATE), app.py checks the capacity itself.
- Login: passwords are stored as salted hashes (werkzeug), never plain text. Admin and student
  accounts are separate (admin table; password_hash column on student). Every page checks the
  role on the server, and every form carries a CSRF token.
