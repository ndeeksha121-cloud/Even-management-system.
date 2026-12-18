"""College Event and Workshop Registration System - Flask + MySQL."""
import os, re, secrets, getpass
from collections import Counter
from datetime import date
from pathlib import Path

import mysql.connector
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

SQL_FILE = Path(__file__).with_name("college_event_system.sql")
DB = dict(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
          user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD"),
          charset="utf8mb4", collation="utf8mb4_unicode_ci")

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True)

# Demo logins (change them from the Account page after signing in).
ADMIN_LOGIN = ("admin", "admin123")
STUDENT_PASSWORD = "student123"          # sample students; new students get their USN in lowercase
_DUMMY = generate_password_hash("not-a-real-password")


# ---------------------------------------------------------------- database
def statements(script):
    """Split a .sql script into statements, honouring DELIMITER lines."""
    delim, buf = ";", []
    for line in script.splitlines():
        s = line.strip()
        if s.upper().startswith("DELIMITER "):
            delim = s.split()[1]
            continue
        if not buf and (not s or s.startswith("--")):
            continue
        buf.append(line)
        code = re.sub(r"\s--\s.*$", "", line).rstrip()
        if code.endswith(delim):
            buf[-1] = code[:-len(delim)]
            yield "\n".join(buf).strip()
            buf = []


def load_database():
    """Run the project SQL file (drops and recreates college_events)."""
    con = mysql.connector.connect(**DB)
    cur = con.cursor()
    for st in statements(SQL_FILE.read_text(encoding="utf-8")):
        cur.execute(st)
        if cur.with_rows:
            cur.fetchall()
    setup_logins(cur)
    con.commit()
    con.close()


def setup_logins(cur):
    """Create the login tables/columns if missing (so older databases upgrade) and seed demo logins."""
    cur.execute("""CREATE TABLE IF NOT EXISTS admin (
        admin_id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(40) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL)""")
    cur.execute("SHOW COLUMNS FROM student LIKE 'password_hash'")
    if not cur.fetchall():
        cur.execute("ALTER TABLE student ADD COLUMN password_hash VARCHAR(255) NULL")
    cur.execute("SELECT COUNT(*) FROM admin")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO admin (username, password_hash) VALUES (%s,%s)",
                    (ADMIN_LOGIN[0], generate_password_hash(ADMIN_LOGIN[1])))
    cur.execute("UPDATE student SET password_hash=%s WHERE password_hash IS NULL",
                (generate_password_hash(STUDENT_PASSWORD),))


def db():
    if "db" not in g:
        g.db = mysql.connector.connect(database="college_events", autocommit=True, **DB)
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()


def query(sql, args=()):
    cur = db().cursor(dictionary=True)
    cur.execute(sql, args)
    return cur.fetchall()


def run(sql, args=()):
    cur = db().cursor()
    cur.execute(sql, args)
    return cur.rowcount


def attempt(sql, args, success):
    """Run a write; show the database's own message if it is rejected."""
    try:
        run(sql, args)
        flash(success, "ok")
    except mysql.connector.Error as e:
        flash(f"Database rejected this: {e.msg}", "error")


def report_queries():
    """Read Q1..Q11 straight from the SQL file so the screen matches the code."""
    text = SQL_FILE.read_text(encoding="utf-8")
    section = text.split("4. SQL TASKS", 1)[1].split("5. TESTING", 1)[0]
    found = re.findall(r"^-- (Q\w+)\. (.*?)\n(.*?;)", section, re.M | re.S)
    return [dict(id=i, title=t.strip(), sql=s.strip()) for i, t, s in found]


# ---------------------------------------------------------------- security
@app.before_request
def guard():
    """CSRF check, then role-based access: admin sees everything, students only their portal."""
    session.setdefault("token", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("token") != session["token"]:
        abort(400, "Page expired. Go back and reload.")
    ep, role = request.endpoint, session.get("role")
    if ep in (None, "static", "login"):
        return
    if not role:
        return redirect(url_for("login"))
    if ep in ("logout", "password", "certificate"):      # certificate checks ownership itself
        return
    if ep.startswith("my_"):
        if role != "student":
            return back("dashboard")
        if not query("SELECT 1 FROM student WHERE student_id=%s", (session["uid"],)):
            session.clear()
            flash("Your student record no longer exists.", "error")
            return back("login")
    elif role != "admin":
        flash("That page is for administrators only.", "error")
        return back("my_home")


@app.context_processor
def inject():
    return dict(today=date.today(), token=session.get("token"))


def back(endpoint, **kw):
    return redirect(url_for(endpoint, **kw))


# ---------------------------------------------------------------- login
@app.route("/login", methods=["GET", "POST"])
def login():
    role = request.values.get("role", "student")
    role = role if role in ("student", "admin") else "student"
    if session.get("role"):
        return back("dashboard" if session["role"] == "admin" else "my_home")
    if request.method == "POST":
        ident, pw = request.form["identifier"].strip(), request.form["password"]
        if role == "admin":
            rows = query("SELECT admin_id uid, username name, password_hash FROM admin WHERE username=%s", (ident,))
        else:
            rows = query("SELECT student_id uid, name, password_hash FROM student WHERE usn=%s", (ident.upper(),))
        user = rows[0] if rows else None
        good = bool(user and user["password_hash"])
        ok = check_password_hash(user["password_hash"] if good else _DUMMY, pw) and good
        if ok:
            session.clear()
            session.update(token=secrets.token_hex(16), role=role, uid=user["uid"], name=user["name"])
            flash(f"Welcome, {user['name']}.", "ok")
            return back("dashboard" if role == "admin" else "my_home")
        flash("Wrong " + ("username" if role == "admin" else "USN") + " or password.", "error")
        return back("login", role=role)
    return render_template("login.html", role=role)


@app.post("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "ok")
    return back("login")


@app.route("/password", methods=["GET", "POST"])
def password():
    if request.method == "POST":
        f = request.form
        table, key = ("admin", "admin_id") if session["role"] == "admin" else ("student", "student_id")
        row = query(f"SELECT password_hash FROM {table} WHERE {key}=%s", (session["uid"],))
        if not row or not check_password_hash(row[0]["password_hash"] or _DUMMY, f["current"]):
            flash("Your current password is wrong.", "error")
        elif len(f["new"]) < 8:
            flash("The new password must be at least 8 characters.", "error")
        elif f["new"] != f["confirm"]:
            flash("The two new passwords do not match.", "error")
        else:
            run(f"UPDATE {table} SET password_hash=%s WHERE {key}=%s", (generate_password_hash(f["new"]), session["uid"]))
            flash("Password changed.", "ok")
        return back("password")
    return render_template("password.html")


# ---------------------------------------------------------------- student portal
@app.route("/portal")
def my_home():
    sid = session["uid"]
    me = query("SELECT * FROM student WHERE student_id=%s", (sid,))[0]
    rows = query("""SELECT r.reg_id, r.status reg_status, r.reg_date, e.title, e.event_type, e.event_date, e.venue,
                    a.status attendance_status, c.certificate_id, c.certificate_no
                    FROM registration r JOIN event e ON e.event_id=r.event_id
                    LEFT JOIN attendance a ON a.reg_id=r.reg_id
                    LEFT JOIN certificate c ON c.reg_id=r.reg_id
                    WHERE r.student_id=%s ORDER BY e.event_date DESC""", (sid,))
    stats = dict(active=sum(r["reg_status"] == "Registered" for r in rows),
                 attended=sum(r["attendance_status"] == "Present" for r in rows),
                 certs=sum(bool(r["certificate_id"]) for r in rows))
    return render_template("my_home.html", me=me, rows=rows, stats=stats)


@app.route("/portal/events")
def my_events():
    rows = query("""SELECT e.*, co.name coordinator,
                    (SELECT COUNT(*) FROM registration r WHERE r.event_id=e.event_id AND r.status='Registered') registered,
                    m.reg_id my_reg, m.status my_status
                    FROM event e JOIN coordinator co ON co.coordinator_id=e.coordinator_id
                    LEFT JOIN registration m ON m.event_id=e.event_id AND m.student_id=%s
                    WHERE e.event_date>=%s ORDER BY e.event_date""", (session["uid"], date.today()))
    return render_template("my_events.html", events=rows)


@app.post("/portal/events/<int:event_id>/register")
def my_register(event_id):
    ev = query("SELECT event_date FROM event WHERE event_id=%s", (event_id,))
    if not ev or ev[0]["event_date"] < date.today():
        flash("Registration for this event is closed.", "error")
    else:
        register(session["uid"], event_id)
    return back("my_events")


@app.post("/portal/registrations/<int:reg_id>/cancel")
def my_cancel(reg_id):
    row = query("""SELECT e.event_date FROM registration r JOIN event e ON e.event_id=r.event_id
                   WHERE r.reg_id=%s AND r.student_id=%s""", (reg_id, session["uid"]))
    if not row:
        abort(404)
    if row[0]["event_date"] < date.today() or query("SELECT 1 FROM attendance WHERE reg_id=%s", (reg_id,)):
        flash("This registration can no longer be cancelled.", "error")
    else:
        attempt("UPDATE registration SET status='Cancelled' WHERE reg_id=%s", (reg_id,), "Registration cancelled.")
    return back("my_home")


# ---------------------------------------------------------------- admin pages
@app.route("/")
def dashboard():
    counts = query("""SELECT (SELECT COUNT(*) FROM event) events,
        (SELECT COUNT(*) FROM student) students,
        (SELECT COUNT(*) FROM registration WHERE status='Registered') registrations,
        (SELECT COUNT(*) FROM certificate) certificates""")[0]
    q = {r["id"]: r for r in report_queries()}
    return render_template("dashboard.html", counts=counts, top=query(q["Q1"]["sql"][:-1]),
                           multi=query(q["Q2"]["sql"][:-1]), pct=query(q["Q3"]["sql"][:-1]))


@app.route("/events", methods=["GET", "POST"])
def events():
    if request.method == "POST":
        f = request.form
        attempt("""INSERT INTO event (title,event_type,description,event_date,venue,capacity,coordinator_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (f["title"].strip(), f["event_type"], f["description"].strip(), f["event_date"],
                 f["venue"].strip(), f["capacity"], f["coordinator_id"]), "Event created.")
        return back("events")
    rows = query("""SELECT e.*, COUNT(r.reg_id) registered FROM event e
                    LEFT JOIN registration r ON r.event_id=e.event_id AND r.status='Registered'
                    GROUP BY e.event_id ORDER BY e.event_date""")
    return render_template("events.html", events=rows,
                           coordinators=query("SELECT * FROM coordinator ORDER BY name"))


@app.post("/events/<int:event_id>/coordinator")
def assign(event_id):
    attempt("UPDATE event SET coordinator_id=%s WHERE event_id=%s",
            (request.form["coordinator_id"], event_id), "Coordinator assigned.")
    return back("events")


@app.route("/coordinators", methods=["GET", "POST"])
def coordinators():
    if request.method == "POST":
        f = request.form
        attempt("INSERT INTO coordinator (name,email,phone,department) VALUES (%s,%s,%s,%s)",
                (f["name"].strip(), f["email"].strip(), f["phone"].strip(), f["department"].strip()),
                "Coordinator added.")
        return back("coordinators")
    return render_template("coordinators.html", rows=query(
        """SELECT c.*, COUNT(e.event_id) handled, GROUP_CONCAT(e.title SEPARATOR ', ') titles
           FROM coordinator c LEFT JOIN event e USING (coordinator_id)
           GROUP BY c.coordinator_id ORDER BY c.name"""))


@app.route("/students", methods=["GET", "POST"])
def students():
    if request.method == "POST":
        f = request.form
        usn = f["usn"].strip().upper()
        attempt("""INSERT INTO student (usn,name,email,phone,department,year_of_study,password_hash)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (usn, f["name"].strip(), f["email"].strip(), f["phone"].strip(),
                 f["department"].strip().upper(), f["year_of_study"], generate_password_hash(usn.lower())),
                f"Student added. Their first password is their USN in lowercase ({usn.lower()}).")
        return back("students")
    return render_template("students.html", rows=query("SELECT * FROM student ORDER BY usn"))


@app.route("/registrations", methods=["GET", "POST"])
def registrations():
    if request.method == "POST":
        register(request.form["student_id"], request.form["event_id"])
        return back("registrations")
    return render_template(
        "registrations.html",
        students=query("SELECT student_id,usn,name FROM student ORDER BY name"),
        events=query("SELECT event_id,title,event_date FROM event WHERE event_date>=%s ORDER BY event_date",
                     (date.today(),)),
        rows=query("""SELECT v.*, r.reg_date, e.event_date>=%s AS open
                      FROM v_registration_details v JOIN registration r USING (reg_id)
                      JOIN event e ON e.event_id=r.event_id ORDER BY v.reg_id DESC""", (date.today(),)))


def register(student_id, event_id):
    old = query("SELECT reg_id,status FROM registration WHERE student_id=%s AND event_id=%s",
                (student_id, event_id))
    if old and old[0]["status"] == "Cancelled":
        # The capacity trigger fires only on INSERT, so re-activation is checked here.
        n = run("""UPDATE registration SET status='Registered', reg_date=CURRENT_DATE
                   WHERE reg_id=%s AND (SELECT capacity FROM event WHERE event_id=%s) >
                   (SELECT n FROM (SELECT COUNT(*) n FROM registration
                    WHERE event_id=%s AND status='Registered') t)""",
                (old[0]["reg_id"], event_id, event_id))
        flash("Registration re-activated." if n else "Registration failed: event is full",
              "ok" if n else "error")
    else:
        attempt("INSERT INTO registration (student_id,event_id) VALUES (%s,%s)",
                (student_id, event_id), "Student registered.")


@app.post("/registrations/<int:reg_id>/cancel")
def cancel(reg_id):
    if query("SELECT 1 FROM attendance WHERE reg_id=%s", (reg_id,)):
        flash("Attendance is already marked, so this cannot be cancelled.", "error")
    else:
        attempt("UPDATE registration SET status='Cancelled' WHERE reg_id=%s", (reg_id,),
                "Registration cancelled.")
    return back("registrations")


@app.route("/attendance", methods=["GET", "POST"])
def attendance():
    event_id = request.values.get("event_id", type=int)
    event = query("SELECT * FROM event WHERE event_id=%s", (event_id,))
    event = event[0] if event else None
    rows = query("""SELECT r.reg_id,s.usn,s.name,a.status, c.certificate_id FROM registration r
                    JOIN student s USING (student_id)
                    LEFT JOIN attendance a ON a.reg_id=r.reg_id
                    LEFT JOIN certificate c ON c.reg_id=r.reg_id
                    WHERE r.event_id=%s AND r.status='Registered' ORDER BY s.usn""", (event_id,))
    future = bool(event) and event["event_date"] > date.today()
    if request.method == "POST" and event and not future:
        saved = locked = 0
        for r in rows:
            status = request.form.get(f"a{r['reg_id']}")
            if status not in ("Present", "Absent") or status == r["status"]:
                continue
            if r["certificate_id"]:
                locked += 1
                continue
            run("""INSERT INTO attendance (reg_id,status,marked_on) VALUES (%s,%s,CURRENT_DATE)
                   ON DUPLICATE KEY UPDATE status=VALUES(status), marked_on=VALUES(marked_on)""",
                (r["reg_id"], status))
            saved += 1
        flash(f"Attendance saved ({saved} changed).", "ok")
        if locked:
            flash(f"{locked} not changed: certificate already issued.", "error")
        return back("attendance", event_id=event_id)
    return render_template("attendance.html", event=event, rows=rows, future=future,
                           events=query("SELECT event_id,title,event_date FROM event ORDER BY event_date"))


@app.route("/certificates", methods=["GET", "POST"])
def certificates():
    if request.method == "POST":
        before = query("SELECT COUNT(*) n FROM certificate")[0]["n"]
        run("CALL issue_certificates(%s)", (request.form["event_id"],))
        new = query("SELECT COUNT(*) n FROM certificate")[0]["n"] - before
        flash(f"issue_certificates() ran: {new} new certificate(s).", "ok")
        return back("certificates")
    return render_template(
        "certificates.html",
        events=query("SELECT event_id,title FROM event WHERE event_date<=%s ORDER BY event_date", (date.today(),)),
        rows=query("""SELECT c.*, s.name, s.usn, e.title FROM certificate c
                      JOIN registration r USING (reg_id) JOIN student s USING (student_id)
                      JOIN event e USING (event_id) ORDER BY c.certificate_no"""))


@app.route("/certificates/<int:cid>")
def certificate(cid):
    row = query("""SELECT c.certificate_no,c.issue_date,s.name,s.usn,s.department,e.title,e.event_type,
                   e.event_date,co.name coordinator, r.student_id sid FROM certificate c
                   JOIN registration r USING (reg_id) JOIN student s USING (student_id)
                   JOIN event e USING (event_id)
                   JOIN coordinator co ON co.coordinator_id=e.coordinator_id
                   WHERE c.certificate_id=%s""", (cid,))
    if not row or (session["role"] == "student" and row[0]["sid"] != session["uid"]):
        abort(404)
    return render_template("certificate.html", c=row[0])


# ---------------------------------------------------------------- report analysis
EMPTY = {"Q2": "No student has attended more than one event yet.", "Q2b": "No student has registered for more than one event yet.",
         "Q6": "Every event has at least one registration, so nothing needs flagging.",
         "Q7": "No absences recorded, so every registered student who was marked has attended."}


def _names(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _pct(a, b):
    return round(100 * a / b, 1) if b else 0


def _chart(title, pairs, unit=""):
    vals = [float(v or 0) for _, v in pairs]
    items = [(l, int(v) if v == int(v) else round(v, 1)) for (l, _), v in zip(pairs, vals)]
    return dict(title=title, unit=unit, items=items, max=100 if unit == "%" else (max(vals) or 1))


def analyse(qid, d):
    """Turn a report's result rows into plain-English findings plus a small bar chart."""
    if not d:
        return [EMPTY.get(qid, "This report returned no rows, so there is nothing to analyse yet.")], None
    n, out, chart = len(d), [], None
    f = lambda k: [float(x[k] or 0) for x in d]
    if qid == "Q1":
        total = query("SELECT COUNT(*) n FROM registration WHERE status='Registered'")[0]["n"]
        best, who = int(d[0]["total_registrations"]), _names(x["title"] for x in d)
        out.append(f"{who} tie for the most registrations, {best} each." if n > 1 else f"{who} has the most registrations ({best}).")
        out.append(f"That is {_pct(best, total)}% of all {total} active registrations" + (" for each event." if n > 1 else "."))
        per = query("""SELECT e.title l, COUNT(r.reg_id) v FROM event e LEFT JOIN registration r
                       ON r.event_id=e.event_id AND r.status='Registered' GROUP BY e.event_id, e.title ORDER BY v DESC""")
        chart = _chart("Active registrations per event", [(x["l"], x["v"]) for x in per])
        quiet = [x["l"] for x in per if x["v"] == 0]
        if quiet:
            out.append(f"No registrations yet for {_names(quiet)}.")
    elif qid in ("Q2", "Q2b"):
        k, verb = ("events_attended", "attended") if qid == "Q2" else ("events_registered", "registered for")
        total, mx = query("SELECT COUNT(*) n FROM student")[0]["n"], max(f(k))
        lead = [x["name"] for x in d if float(x[k]) == mx]
        out.append(f"{n} of {total} students ({_pct(n, total)}%) {verb} more than one event.")
        out.append(f"{_names(lead)} {'is the most active' if len(lead) == 1 else 'are the most active'}, with {int(mx)} events{'' if len(lead) == 1 else ' each'}.")
        chart = _chart(f"Events {verb} per student", [(x["name"], x[k]) for x in d])
    elif qid == "Q3":
        reg, pres = sum(f("registered")), sum(f("present"))
        out.append(f"Overall, {int(pres)} of {int(reg)} registered students attended ({_pct(pres, reg)}%).")
        marked = [x for x in d if float(x["present"]) > 0]
        if marked:
            hi, lo = max(marked, key=lambda x: float(x["attendance_pct"])), min(marked, key=lambda x: float(x["attendance_pct"]))
            out.append(f"Best attendance: {hi['title']} ({float(hi['attendance_pct'])}%). Lowest among events with attendance marked: {lo['title']} ({float(lo['attendance_pct'])}%).")
        zero = [x["title"] for x in d if float(x["present"]) == 0]
        if zero:
            out.append(f"No attendance is recorded for {_names(zero)} (0%). That usually means the event has not been held yet.")
        chart = _chart("Attendance % per event", [(x["title"], x["attendance_pct"]) for x in d], "%")
    elif qid == "Q4":
        perfect, never = [x for x in d if float(x["attendance_pct"]) == 100], [x for x in d if float(x["attendance_pct"]) == 0]
        out.append(f"Average student attendance across completed events is {round(sum(f('attendance_pct')) / n, 1)}%.")
        out.append(f"{len(perfect)} of {n} students attended every event they registered for.")
        if never:
            out.append(f"{len(never)} of {n} students registered but never attended" + (f": {_names(x['name'] for x in never)}." if len(never) <= 4 else "."))
        chart = _chart("Attendance % per student", [(x["name"], x["attendance_pct"]) for x in d], "%")
    elif qid == "Q5":
        cap, reg = sum(f("capacity")), sum(f("registered"))
        fill = lambda x: float(x["registered"]) / float(x["capacity"]) * 100
        hi, lo = max(d, key=fill), min(d, key=fill)
        out.append(f"{int(reg)} of {int(cap)} seats are taken across {n} events ({_pct(reg, cap)}% utilisation).")
        out.append(f"Fullest: {hi['title']} ({round(fill(hi), 1)}% filled, {hi['seats_left']} seats left). Emptiest: {lo['title']} ({round(fill(lo), 1)}% filled).")
        chart = _chart("Seats filled per event", [(x["title"], round(fill(x), 1)) for x in d], "%")
    elif qid == "Q6":
        out.append(f"{n} event(s) have no registrations: {_names(x['title'] for x in d)}.")
        out.append("Consider promoting them, or check whether registration has opened.")
    elif qid == "Q7":
        by_s, by_e = Counter(x["name"] for x in d), Counter(x["title"] for x in d)
        (te, tec), (ts, tc) = by_e.most_common(1)[0], by_s.most_common(1)[0]
        out.append(f"{n} absences recorded across {len(by_e)} events.")
        out.append(f"{te} had the most no-shows ({tec}).")
        out.append(f"{ts} was absent most often ({tc} times)." if tc > 1 else "No student was absent more than once.")
        chart = _chart("Absences per event", list(by_e.items()))
    elif qid == "Q8":
        pres, by = query("SELECT COUNT(*) n FROM attendance WHERE status='Present'")[0]["n"], Counter(x["event"] for x in d)
        out.append(f"{n} certificates have been issued across {len(by)} events.")
        out.append(f"{pres - n} present student(s) are still waiting. Use Issue certificates." if pres > n else "Every student marked present has a certificate.")
        chart = _chart("Certificates per event", list(by.items()))
    elif qid == "Q9":
        mx, mn = max(f("events_handled")), min(f("events_handled"))
        lead = [x["name"] for x in d if float(x["events_handled"]) == mx]
        out.append(f"{_names(lead)} {'handles' if len(lead) == 1 else 'handle'} the most events ({int(mx)}{'' if len(lead) == 1 else ' each'}).")
        out.append("Workload is evenly spread across coordinators." if mx == mn else f"Coordinators with {int(mn)} event(s) have room to take more.")
        chart = _chart("Events handled per coordinator", [(x["name"], x["events_handled"]) for x in d])
    elif qid == "Q10":
        tot, top = sum(f("registrations")), d[0]
        out.append(f"{top['department']} leads participation with {top['registrations']} registrations ({_pct(float(top['registrations']), tot)}% of {int(tot)}).")
        if n > 1:
            out.append(f"{d[-1]['department']} has the fewest ({d[-1]['registrations']}). Targeted outreach could balance participation.")
        chart = _chart("Registrations per department", [(x["department"], x["registrations"]) for x in d])
    elif qid == "Q11":
        c, marked = Counter(x["attendance_status"] or "Not marked" for x in d), 0
        out.append(f"{d[0]['event_title']} has {n} registration record(s): {c['Present']} present, {c['Absent']} absent, {c['Not marked']} not marked.")
        marked = c["Present"] + c["Absent"]
        if marked:
            out.append(f"Attendance rate among marked students: {_pct(c['Present'], marked)}%.")
        cancelled = sum(x["reg_status"] == "Cancelled" for x in d)
        if cancelled:
            out.append(f"{cancelled} registration(s) were cancelled.")
        chart = _chart("Students by attendance status", list(c.items()))
    else:
        out.append(f"{n} rows returned.")
    return out, chart


@app.route("/reports")
def reports():
    qs = report_queries()
    chosen = next((q for q in qs if q["id"] == request.args.get("q")), qs[0])
    cur = db().cursor()
    cur.execute(chosen["sql"][:-1])
    rows = cur.fetchall()
    analysis, chart = analyse(chosen["id"], [dict(zip(cur.column_names, r)) for r in rows])
    return render_template("reports.html", queries=qs, q=chosen, cols=cur.column_names, rows=rows,
                           analysis=analysis, chart=chart)


# ---------------------------------------------------------------- single-event analysis report
def event_report(event_id):
    """Everything the admin needs to judge one event: numbers, charts, findings and suggested actions."""
    ev = query("""SELECT e.*, co.name coordinator FROM event e
                  JOIN coordinator co ON co.coordinator_id=e.coordinator_id WHERE e.event_id=%s""", (event_id,))
    if not ev:
        return None
    ev = ev[0]
    regs = query("""SELECT r.reg_id, r.reg_date, r.status reg_status, s.usn, s.name, s.department,
                           s.year_of_study, a.status att, c.certificate_no
                    FROM registration r JOIN student s ON s.student_id=r.student_id
                    LEFT JOIN attendance a ON a.reg_id=r.reg_id
                    LEFT JOIN certificate c ON c.reg_id=r.reg_id
                    WHERE r.event_id=%s ORDER BY s.usn""", (event_id,))
    active = [x for x in regs if x["reg_status"] == "Registered"]
    cancelled = len(regs) - len(active)
    present = sum(x["att"] == "Present" for x in active)
    absent = sum(x["att"] == "Absent" for x in active)
    unmarked = len(active) - present - absent
    certs = sum(bool(x["certificate_no"]) for x in active)
    cap, n = ev["capacity"], len(active)
    days_to = (ev["event_date"] - date.today()).days
    state = "Upcoming" if days_to > 0 else "Today" if days_to == 0 else "Completed"
    held = days_to <= 0
    marked = present + absent
    att_rate = _pct(present, marked) if marked else None
    fill = _pct(n, cap)

    # how this event compares with the rest
    per = query("""SELECT e.event_id, COUNT(r.reg_id) n FROM event e LEFT JOIN registration r
                   ON r.event_id=e.event_id AND r.status='Registered' GROUP BY e.event_id""")
    rank, total_events = 1 + sum(x["n"] > n for x in per), len(per)
    others = query("""SELECT SUM(a.status='Present') p, COUNT(*) m FROM attendance a
                      JOIN registration r ON r.reg_id=a.reg_id
                      WHERE r.status='Registered' AND r.event_id<>%s""", (event_id,))[0]
    other_rate = _pct(float(others["p"] or 0), others["m"]) if others["m"] else None

    # breakdowns
    dept = Counter(x["department"] for x in active).most_common()
    year = sorted(Counter(x["year_of_study"] for x in active).items())
    days = sorted(Counter(x["reg_date"] for x in active).items())
    lead = [(ev["event_date"] - x["reg_date"]).days for x in active]

    # findings
    out = []
    when = {"Upcoming": f"is {days_to} day(s) away", "Today": "is being held today",
            "Completed": f"was held {-days_to} day(s) ago"}[state]
    out.append(f"{ev['title']} ({ev['event_type']}, {ev['venue']}) {when}. Coordinator: {ev['coordinator']}.")
    out.append(f"{n} of {cap} seats are taken ({fill}%), {cap - n} left."
               + (" The event is full." if n >= cap else ""))
    out.append(f"It ranks #{rank} of {total_events} events by registrations.")
    if cancelled:
        out.append(f"{cancelled} registration(s) were cancelled ({_pct(cancelled, len(regs))}% of all sign-ups).")
    if dept:
        top, cnt = dept[0]
        out.append(f"{top} sends the most students ({cnt}, {_pct(cnt, n)}% of registrations)"
                   + (f"; {len(dept)} departments took part." if len(dept) > 1 else "."))
    if lead and days:
        pk, pc = max(days, key=lambda d: d[1])
        out.append(f"Students registered on average {round(sum(lead) / len(lead), 1)} day(s) before the event; "
                   f"the busiest sign-up day was {pk.strftime('%d %b')} ({pc}).")
    if held and marked:
        line = f"Attendance rate: {att_rate}% ({present} present, {absent} absent"
        line += f", {unmarked} not marked)." if unmarked else ")."
        if other_rate is not None:
            diff = round(att_rate - other_rate, 1)
            line += (f" That is {abs(diff)} points {'above' if diff > 0 else 'below'} the {other_rate}% average of other events."
                     if diff else f" That matches the {other_rate}% average of other events.")
        out.append(line)
    elif held:
        out.append("Attendance has not been marked yet.")
    if certs or present:
        out.append(f"{certs} of {present} present student(s) have certificates.")

    # suggested actions
    act = []
    if state == "Upcoming" and fill < 50 and days_to <= 14:
        act.append("Registrations are low and the event is close. Promote it to departments that have not signed up.")
    if state == "Upcoming" and n < cap and fill >= 90:
        act.append("Almost full. Close registration soon or consider a bigger venue.")
    if n >= cap:
        act.append("The event is full. A bigger venue or a second session would absorb the extra demand.")
    if held and unmarked:
        act.append(f"Mark attendance for the {unmarked} student(s) who are still blank.")
    if present > certs:
        act.append(f"Issue certificates: {present - certs} present student(s) are still waiting.")
    if held and att_rate is not None and att_rate < 60:
        act.append("Turnout was low. Send reminders a day before future events.")
    if cancelled and _pct(cancelled, len(regs)) >= 20:
        act.append("Cancellations are high. Find out why students drop out.")
    if not act:
        act.append("Nothing needs attention right now.")

    charts = []
    if days:
        charts.append(_chart("Registrations by date", [(d.strftime("%d %b"), c) for d, c in days]))
    if dept:
        charts.append(_chart("Registrations by department", dept))
    if year:
        charts.append(_chart("Registrations by year of study", [(f"Year {y}", c) for y, c in year]))
    if held and active:
        charts.append(_chart("Attendance", [("Present", present), ("Absent", absent), ("Not marked", unmarked)]))
    kpis = [("Capacity", cap), ("Registered", n), ("Seats left", max(cap - n, 0)), ("Filled", f"{fill}%"),
            ("Cancelled", cancelled), ("Present", present if held else "-"),
            ("Absent", absent if held else "-"),
            ("Attendance", f"{att_rate}%" if att_rate is not None else "-"),
            ("Certificates", certs)]
    return dict(ev=ev, state=state, kpis=kpis, findings=out, actions=act, charts=charts, regs=regs)


@app.route("/event-analysis")
def event_analysis():
    evs = query("SELECT event_id, title, event_date FROM event ORDER BY event_date")
    chosen = request.args.get("event_id", type=int)
    if chosen is None and evs:        # default: most recent event that has already happened, else the first
        past = [e for e in evs if e["event_date"] <= date.today()]
        chosen = (past[-1] if past else evs[0])["event_id"]
    rep = event_report(chosen) if chosen else None
    if chosen and rep is None:
        abort(404)
    return render_template("event_analysis.html", events=evs, chosen=chosen, rep=rep)


TESTS = {
    "duplicate": ("Register the same student twice for one event",
                  "INSERT INTO registration (student_id, event_id) VALUES (1, 1)"),
    "cancelled": ("Mark attendance for a cancelled registration",
                  "INSERT INTO attendance (reg_id, status, marked_on) VALUES (24, 'Present', CURRENT_DATE)"),
    "full": ("Register for an event that is full (capacity temporarily set to 2)",
             "INSERT INTO registration (student_id, event_id) VALUES (1, 5)"),
    "fk": ("Delete a coordinator who still has events",
           "DELETE FROM coordinator WHERE coordinator_id = 1"),
}


@app.route("/tests", methods=["GET", "POST"])
def tests():
    result = None
    if request.method == "POST":
        key = request.form["test"]
        con = db()
        con.start_transaction()          # everything here is rolled back
        try:
            if key == "full":
                run("UPDATE event SET capacity=2 WHERE event_id=5")
            run(TESTS[key][1])
            result = (key, False, "The statement was accepted (the data may have changed since the sample load).")
        except mysql.connector.Error as e:
            result = (key, True, f"ERROR {e.errno}: {e.msg}")
        finally:
            con.rollback()
    return render_template("tests.html", tests=TESTS, result=result)


@app.post("/events/<int:event_id>/delete")
def delete_event(event_id):
    attempt("DELETE FROM event WHERE event_id=%s", (event_id,),
            "Event deleted along with its registrations, attendance and certificates.")
    return back("events")


@app.post("/students/<int:student_id>/delete")
def delete_student(student_id):
    attempt("DELETE FROM student WHERE student_id=%s", (student_id,), "Student deleted.")
    return back("students")


@app.post("/coordinators/<int:coordinator_id>/delete")
def delete_coordinator(coordinator_id):
    attempt("DELETE FROM coordinator WHERE coordinator_id=%s", (coordinator_id,), "Coordinator deleted.")
    return back("coordinators")


@app.post("/clear")
def clear():
    """Delete ALL data (tables stay, so you can start with your own records)."""
    cur = db().cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS=0")
    for t in ("certificate", "attendance", "registration", "event", "student", "coordinator"):
        cur.execute(f"TRUNCATE TABLE {t}")
    cur.execute("SET FOREIGN_KEY_CHECKS=1")
    flash("All data deleted. Add coordinators first, then events and students.", "ok")
    return back("dashboard")


@app.post("/reset")
def reset():
    load_database()
    flash("Sample data restored.", "ok")
    return back("dashboard")


if __name__ == "__main__":
    if DB["password"] is None:
        DB["password"] = getpass.getpass(f"MySQL password for user '{DB['user']}': ")
    con = mysql.connector.connect(**DB)
    cur = con.cursor()
    cur.execute("SHOW DATABASES LIKE 'college_events'")
    exists = cur.fetchall()
    con.close()
    if not exists:
        print("Creating the college_events database...")
        load_database()
    else:                                   # older database: add the login tables/columns
        con = mysql.connector.connect(database="college_events", **DB)
        setup_logins(con.cursor())
        con.commit()
        con.close()
    print("Open http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=int(os.getenv("APP_PORT", "5000")))
