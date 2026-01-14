from datetime import datetime, timedelta, date
import random
import string

from flask import Flask, render_template, redirect, url_for, request, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user

from config import Config
from models import db, User, Faculty, Course, Enrollment, ClassSession, Attendance


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = "login"
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # ---------------- Helpers ----------------
    def role_required(role: str) -> bool:
        return current_user.is_authenticated and current_user.role == role

    def ensure_student_enrollments(student: User):
        courses = Course.query.filter_by(faculty_id=student.faculty_id).all()
        for c in courses:
            e = Enrollment.query.filter_by(student_id=student.id, course_id=c.id).first()
            if not e:
                db.session.add(Enrollment(student_id=student.id, course_id=c.id, professor_id=c.professor_id))
            else:
                if e.professor_id != c.professor_id:
                    e.professor_id = c.professor_id
        db.session.commit()

    def assign_all_students_for_course(course: Course):
        Enrollment.query.filter_by(course_id=course.id).update({"professor_id": course.professor_id})
        db.session.commit()

    def make_code(n=5) -> str:
        alphabet = string.ascii_uppercase + string.digits
        return "".join(random.choice(alphabet) for _ in range(n))

    # ---------------- Public pages ----------------
    @app.route("/")
    def index():
        announcements = [
            {"tag": "Admissions", "title": "Spring intake opens February 1", "text": "Merit scholarships available across all faculties."},
            {"tag": "Campus", "title": "Library extended hours", "text": "Open until 22:00 during exam season. Study pods available."},
            {"tag": "Research", "title": "Student Research Week", "text": "Present projects, meet mentors, join labs and clubs."},
        ]
        events = [
            {"day": "WED", "title": "AI for Everyone Workshop", "place": "Innovation Lab", "time": "16:00"},
            {"day": "FRI", "title": "Career Fair: Tech & Business", "place": "Main Hall", "time": "10:00"},
            {"day": "MON", "title": "Open Lecture: Cybersecurity", "place": "Room A2", "time": "18:30"},
        ]
        return render_template("index.html", announcements=announcements, events=events)

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/campus")
    def campus():
        services = [
            {"title": "Smart ID", "text": "One badge for library, labs, and events."},
            {"title": "Digital Library", "text": "Journals, ebooks, reservations, and study pods."},
            {"title": "Student Support", "text": "Advising, mentoring, wellbeing, accessibility."},
            {"title": "Innovation Lab", "text": "A space for prototypes, hackathons, and demos."},
        ]
        return render_template("campus.html", services=services)

    # ---------------- Auth (EMAIL LOGIN) ----------------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            user = User.query.filter_by(email=email).first()
            if not user or not user.check_password(password):
                flash("Invalid email or password.", "danger")
                return render_template("login.html")

            login_user(user)
            flash("Welcome back.", "success")
            return redirect(url_for("dashboard"))

        return render_template("login.html")

    @app.route("/create-account", methods=["GET", "POST"], endpoint="create_account")
    def create_account():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        faculties = Faculty.query.order_by(Faculty.name).all()

        if request.method == "POST":
            role = request.form.get("role", "student").strip()
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            faculty_id = request.form.get("faculty_id", "").strip()

            if role not in ("student", "professor"):
                flash("Invalid role.", "danger")
                return render_template("register.html", faculties=faculties)

            if not username or not email or not password or not faculty_id:
                flash("Please fill in all fields.", "danger")
                return render_template("register.html", faculties=faculties)

            if User.query.filter((User.username == username) | (User.email == email)).first():
                flash("Username or email already exists.", "danger")
                return render_template("register.html", faculties=faculties)

            faculty = db.session.get(Faculty, int(faculty_id))
            if not faculty:
                flash("Invalid faculty.", "danger")
                return render_template("register.html", faculties=faculties)

            user = User(username=username, email=email, role=role, faculty_id=faculty.id)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()

            if user.is_student:
                ensure_student_enrollments(user)

            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))

        return render_template("register.html", faculties=faculties)

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        flash("Logged out.", "info")
        return redirect(url_for("index"))

    # ---------------- Dashboards ----------------
    @app.route("/dashboard")
    @login_required
    def dashboard():
        if current_user.is_student:
            return redirect(url_for("student_dashboard"))
        return redirect(url_for("professor_dashboard"))

    # ---------- Student ----------
    @app.route("/student")
    @login_required
    def student_dashboard():
        if not role_required("student"):
            return redirect(url_for("unauthorized"))

        ensure_student_enrollments(current_user)

        # courses + grade rows
        enrolls = Enrollment.query.filter_by(student_id=current_user.id).all()
        rows = []
        for e in enrolls:
            course = db.session.get(Course, e.course_id)
            professor = db.session.get(User, e.professor_id) if e.professor_id else None
            rows.append({
                "course_id": course.id,
                "course_name": course.name,
                "professor_name": professor.username if professor else None,
                "grade": e.grade
            })
        rows.sort(key=lambda r: r["course_name"].lower())

        # attendance summary (published sessions only)
        attendance_summary = []
        for r in rows:
            published_sessions = ClassSession.query.filter_by(
                course_id=r["course_id"],
                status="published"
            ).count()

            presents = (
                Attendance.query.join(ClassSession, Attendance.session_id == ClassSession.id)
                .filter(
                    Attendance.student_id == current_user.id,
                    ClassSession.course_id == r["course_id"],
                    ClassSession.status == "published",
                    Attendance.status.in_(["present", "late"])
                ).count()
            )

            percent = 0
            if published_sessions > 0:
                percent = round((presents / published_sessions) * 100)

            attendance_summary.append({
                "course_id": r["course_id"],
                "course_name": r["course_name"],
                "published_sessions": published_sessions,
                "present_like": presents,
                "percent": percent
            })

        faculty = db.session.get(Faculty, current_user.faculty_id)
        return render_template(
            "student_dashboard.html",
            faculty=faculty,
            rows=rows,
            attendance_summary=attendance_summary
        )

    @app.route("/student/checkin", methods=["POST"])
    @login_required
    def student_checkin():
        if not role_required("student"):
            return redirect(url_for("unauthorized"))

        code = request.form.get("code", "").strip().upper()
        if not code:
            flash("Enter the attendance code.", "danger")
            return redirect(url_for("student_dashboard"))

        session = ClassSession.query.filter_by(checkin_code=code, status="open").first()
        if not session:
            flash("Invalid or expired code.", "danger")
            return redirect(url_for("student_dashboard"))

        if session.expires_at and datetime.utcnow() > session.expires_at:
            flash("This attendance session has expired.", "danger")
            return redirect(url_for("student_dashboard"))

        # student must be enrolled in the course
        enrollment = Enrollment.query.filter_by(student_id=current_user.id, course_id=session.course_id).first()
        if not enrollment:
            flash("You are not enrolled in that course.", "danger")
            return redirect(url_for("student_dashboard"))

        att = Attendance.query.filter_by(session_id=session.id, student_id=current_user.id).first()
        if not att:
            # safety (should exist, but just in case)
            att = Attendance(session_id=session.id, student_id=current_user.id, status="present", marked_at=datetime.utcnow())
            db.session.add(att)
        else:
            att.status = "present"
            att.marked_at = datetime.utcnow()

        db.session.commit()
        flash("Checked in successfully ✅", "success")
        return redirect(url_for("student_dashboard"))

    @app.route("/student/attendance/<int:course_id>")
    @login_required
    def student_attendance(course_id: int):
        if not role_required("student"):
            return redirect(url_for("unauthorized"))

        # must be enrolled
        enrollment = Enrollment.query.filter_by(student_id=current_user.id, course_id=course_id).first()
        if not enrollment:
            return redirect(url_for("unauthorized"))

        course = db.session.get(Course, course_id)

        sessions = ClassSession.query.filter_by(course_id=course_id, status="published").order_by(ClassSession.session_date.desc()).all()

        history = []
        for s in sessions:
            att = Attendance.query.filter_by(session_id=s.id, student_id=current_user.id).first()
            history.append({
                "date": s.session_date,
                "topic": s.topic,
                "status": att.status if att else "absent"
            })

        return render_template("student_attendance.html", course=course, history=history)

    # ---------- Professor ----------
    @app.route("/professor")
    @login_required
    def professor_dashboard():
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        faculty = db.session.get(Faculty, current_user.faculty_id)

        fac_courses = Course.query.filter_by(faculty_id=current_user.faculty_id).order_by(Course.name).all()
        courses = []
        for c in fac_courses:
            taken_by = db.session.get(User, c.professor_id) if c.professor_id else None
            courses.append({
                "id": c.id,
                "name": c.name,
                "is_mine": c.professor_id == current_user.id,
                "taken_by": taken_by.username if taken_by else None
            })

        return render_template("professor_dashboard.html", faculty=faculty, courses=courses)

    @app.route("/professor/teach", methods=["POST"])
    @login_required
    def professor_teach():
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        course_id = request.form.get("course_id", "").strip()
        course = db.session.get(Course, int(course_id)) if course_id else None
        if not course:
            flash("Course not found.", "danger")
            return redirect(url_for("professor_dashboard"))

        if course.faculty_id != current_user.faculty_id:
            flash("You can only teach courses from your faculty.", "danger")
            return redirect(url_for("professor_dashboard"))

        if course.professor_id and course.professor_id != current_user.id:
            flash("This course is already taken by another professor.", "warning")
            return redirect(url_for("professor_dashboard"))

        course.professor_id = current_user.id
        db.session.commit()

        assign_all_students_for_course(course)
        flash("You are now teaching this course. Students were assigned automatically.", "success")
        return redirect(url_for("professor_dashboard"))

    @app.route("/professor/course/<int:course_id>")
    @login_required
    def professor_course(course_id: int):
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        course = db.session.get(Course, course_id)
        if not course or course.professor_id != current_user.id:
            return redirect(url_for("unauthorized"))

        enrolls = Enrollment.query.filter_by(course_id=course.id, professor_id=current_user.id).all()

        students = []
        for e in enrolls:
            s = db.session.get(User, e.student_id)
            students.append({
                "enrollment_id": e.id,
                "username": s.username,
                "email": s.email,
                "grade": e.grade
            })
        students.sort(key=lambda r: r["username"].lower())

        # latest open session (if any)
        open_session = ClassSession.query.filter_by(course_id=course.id, professor_id=current_user.id, status="open").order_by(ClassSession.created_at.desc()).first()

        # published sessions count
        published_count = ClassSession.query.filter_by(course_id=course.id, professor_id=current_user.id, status="published").count()

        return render_template(
            "professor_course.html",
            course=course,
            students=students,
            open_session=open_session,
            published_count=published_count
        )

    # ---------- Attendance (Professor) ----------
    @app.route("/professor/course/<int:course_id>/attendance/start", methods=["POST"])
    @login_required
    def professor_start_attendance(course_id: int):
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        course = db.session.get(Course, course_id)
        if not course or course.professor_id != current_user.id:
            return redirect(url_for("unauthorized"))

        # If an open session already exists, reuse it
        existing = ClassSession.query.filter_by(course_id=course_id, professor_id=current_user.id, status="open").order_by(ClassSession.created_at.desc()).first()
        if existing:
            flash("Attendance is already open for this course.", "info")
            return redirect(url_for("professor_attendance", session_id=existing.id))

        topic = request.form.get("topic", "").strip() or "Regular class"

        session = ClassSession(
            course_id=course_id,
            professor_id=current_user.id,
            session_date=date.today(),
            topic=topic,
            status="open",
            checkin_code=make_code(5),
            expires_at=datetime.utcnow() + timedelta(minutes=25),
        )
        db.session.add(session)
        db.session.commit()

        # create attendance rows for all enrolled students (default absent)
        enrolls = Enrollment.query.filter_by(course_id=course_id, professor_id=current_user.id).all()
        for e in enrolls:
            db.session.add(Attendance(session_id=session.id, student_id=e.student_id, status="absent"))
        db.session.commit()

        flash(f"Attendance started. Code: {session.checkin_code}", "success")
        return redirect(url_for("professor_attendance", session_id=session.id))

    @app.route("/professor/attendance/<int:session_id>")
    @login_required
    def professor_attendance(session_id: int):
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        session = db.session.get(ClassSession, session_id)
        if not session or session.professor_id != current_user.id:
            return redirect(url_for("unauthorized"))

        course = db.session.get(Course, session.course_id)

        # list students + current attendance
        rows = (
            db.session.query(Attendance, User)
            .join(User, Attendance.student_id == User.id)
            .filter(Attendance.session_id == session.id)
            .order_by(User.username)
            .all()
        )

        students = []
        for att, user in rows:
            students.append({
                "attendance_id": att.id,
                "username": user.username,
                "email": user.email,
                "status": att.status
            })

        return render_template("professor_attendance.html", course=course, session=session, students=students)

    @app.route("/professor/attendance/<int:session_id>/save", methods=["POST"])
    @login_required
    def professor_attendance_save(session_id: int):
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        session = db.session.get(ClassSession, session_id)
        if not session or session.professor_id != current_user.id:
            return redirect(url_for("unauthorized"))

        # statuses come as status_<attendance_id>
        updates = 0
        for key, value in request.form.items():
            if not key.startswith("status_"):
                continue
            att_id = key.split("_", 1)[1]
            att = db.session.get(Attendance, int(att_id))
            if not att or att.session_id != session.id:
                continue

            if value not in ("present", "absent", "late", "excused"):
                continue

            att.status = value
            att.marked_at = datetime.utcnow()
            updates += 1

        db.session.commit()
        flash(f"Saved attendance ({updates} updates).", "success")
        return redirect(url_for("professor_attendance", session_id=session.id))

    @app.route("/professor/attendance/<int:session_id>/publish", methods=["POST"])
    @login_required
    def professor_attendance_publish(session_id: int):
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        session = db.session.get(ClassSession, session_id)
        if not session or session.professor_id != current_user.id:
            return redirect(url_for("unauthorized"))

        session.status = "published"
        session.published_at = datetime.utcnow()
        session.checkin_code = None  # close code so nobody can check-in after publish
        session.expires_at = None
        db.session.commit()

        flash("Attendance published. Students can now view it.", "success")
        return redirect(url_for("professor_course", course_id=session.course_id))

    # ---------- Grading ----------
    @app.route("/professor/course/<int:course_id>/gradebook")
    @login_required
    def professor_course_redirect(course_id: int):
        return redirect(url_for("professor_course", course_id=course_id))

    @app.route("/professor/course/<int:course_id>/students")
    @login_required
    def professor_students_redirect(course_id: int):
        return redirect(url_for("professor_course", course_id=course_id))

    @app.route("/professor/grade", methods=["POST"])
    @login_required
    def professor_grade():
        if not role_required("professor"):
            return redirect(url_for("unauthorized"))

        enrollment_id = request.form.get("enrollment_id", "").strip()
        course_id = request.form.get("course_id", "").strip()
        grade_value = request.form.get("grade_value", "").strip()

        if not enrollment_id or not course_id:
            flash("Missing data.", "danger")
            return redirect(url_for("professor_dashboard"))

        try:
            value = float(grade_value)
        except ValueError:
            flash("Grade must be a number.", "danger")
            return redirect(url_for("professor_course", course_id=int(course_id)))

        if not (1 <= value <= 10):
            flash("Grade must be between 1 and 10.", "danger")
            return redirect(url_for("professor_course", course_id=int(course_id)))

        enrollment = db.session.get(Enrollment, int(enrollment_id))
        if not enrollment or enrollment.professor_id != current_user.id:
            flash("You can only grade students assigned to you.", "danger")
            return redirect(url_for("professor_course", course_id=int(course_id)))

        enrollment.grade = value
        db.session.commit()

        flash("Grade saved.", "success")
        return redirect(url_for("professor_course", course_id=int(course_id)))

    @app.route("/unauthorized")
    def unauthorized():
        return render_template("unauthorized.html"), 403

    # ---------------- REST API (optional but useful) ----------------
    @app.get("/api/sessions")
    def api_sessions():
        # /api/sessions?course_id=1
        course_id = request.args.get("course_id", type=int)
        q = ClassSession.query
        if course_id:
            q = q.filter_by(course_id=course_id)
        sessions = q.order_by(ClassSession.created_at.desc()).all()
        return jsonify({
            "sessions": [
                {
                    "id": s.id,
                    "course_id": s.course_id,
                    "professor_id": s.professor_id,
                    "date": s.session_date.isoformat(),
                    "topic": s.topic,
                    "status": s.status,
                    "published_at": s.published_at.isoformat() if s.published_at else None
                } for s in sessions
            ]
        })

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)
