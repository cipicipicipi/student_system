from app import create_app
from models import db, Faculty, Course

app = create_app()

FACULTIES_AND_COURSES = {
    "Faculty of Computer Science": [
        "Programming Fundamentals",
        "Data Structures",
        "Databases",
        "Web Development",
        "Computer Networks",
        "Cybersecurity Basics",
    ],
    "Faculty of Economics & Business": [
        "Microeconomics",
        "Macroeconomics",
        "Accounting",
        "Business Strategy",
        "Marketing Essentials",
        "Entrepreneurship Lab",
    ],
    "Faculty of Engineering": [
        "Engineering Mathematics",
        "Electronics I",
        "Mechanics",
        "CAD Design",
        "Embedded Systems",
        "Robotics Lab",
    ],
    "Faculty of Arts & Communication": [
        "Public Speaking",
        "Media Literacy",
        "Digital Storytelling",
        "Brand Communication",
        "Creative Writing",
        "Visual Culture",
    ],
}

with app.app_context():
    db.drop_all()
    db.create_all()

    faculties = {}
    for fname in FACULTIES_AND_COURSES.keys():
        f = Faculty(name=fname)
        db.session.add(f)
        faculties[fname] = f

    db.session.commit()

    for fname, courses in FACULTIES_AND_COURSES.items():
        faculty = faculties[fname]
        for cname in courses:
            db.session.add(Course(name=cname, faculty_id=faculty.id, professor_id=None))

    db.session.commit()

    print("Database created and seeded successfully.")
