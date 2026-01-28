from openai import OpenAI
import os
from flask import Flask, render_template, request, redirect, session
from supabase import create_client

app = Flask(__name__)
app.secret_key = "secret123"


client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)
# -------------------------
# SUPABASE CONFIG
# -------------------------

SUPABASE_URL = "https://gcegghirqshvrocmfdzp.supabase.co"
SUPABASE_KEY = "sb_secret_1NRmaBX8T3U3GIfQ1FqM1Q_xgXaFl-_"

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# -------------------------
# ROUTES
# -------------------------

@app.route("/")
def home():
    response = supabase.table("courses").select("*").execute()
    courses = response.data
    return render_template("index.html", courses=courses)

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if "role" not in session or session["role"] != "admin":
        return redirect("/login")

    if request.method == "POST":
        course_name = request.form["course"]
        duration = request.form["duration"]

        result = supabase.table("courses").insert({
            "name": course_name,
            "duration": duration
        }).execute()

        course_id = result.data[0]["id"]

        generate_syllabus(course_id)

        return redirect("/")

    return render_template("admin.html")

# -------------------------
# AUTO SYLLABUS
# -------------------------

def generate_syllabus(course_id):
    chapters = [
        "Introduction",
        "Basics",
        "Advanced Concepts",
        "Practice & Projects"
    ]

    day_counter = 1

    for chapter in chapters:
        ch = supabase.table("chapters").insert({
            "course_id": course_id,
            "title": chapter
        }).execute()

        chapter_id = ch.data[0]["id"]

        for i in range(3):
            supabase.table("lessons").insert({
                "chapter_id": chapter_id,
                "day": day_counter,
                "content": f"Lesson content for Day {day_counter}"
            }).execute()
            day_counter += 1

# -------------------------
# LOGIN (TEMP SIMPLE)
# -------------------------

@app.route("/login", methods=["GET", "POST"])

def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]  # Optional for now

        # Fetch user from Supabase table safely
        response = supabase.table("users").select("*").eq("email", email).execute()
        data = response.data

        if data and len(data) > 0:
            user = data[0]  # first matching user

            session["user"] = user["email"]
            session["role"] = user["role"]

            if user["role"] == "admin":
                return redirect("/admin")
            else:
                return redirect("/")
        else:
            return "Invalid login"

    return render_template("login.html")



# -------------------------
# COURSE PAGE
# -------------------------

@app.route("/course/<int:course_id>")
def course(course_id):
    course = supabase.table("courses").select("*").eq("id", course_id).single().execute().data
    chapters = supabase.table("chapters").select("*").eq("course_id", course_id).execute().data
    lessons = supabase.table("lessons").select("*").execute().data

    return render_template(
        "course.html",
        course=course,
        chapters=chapters,
        lessons=lessons
    )

# -------------------------
# RUN
# -------------------------
@app.route("/lesson/<int:lesson_id>")
def lesson(lesson_id):
    if "user" not in session:
        return redirect("/login")

    lesson = supabase.table("lessons") \
        .select("*") \
        .eq("id", lesson_id) \
        .single() \
        .execute().data

    progress = supabase.table("progress") \
        .select("*") \
        .eq("lesson_id", lesson_id) \
        .eq("user_email", session["user"]) \
        .execute().data

    completed = progress[0]["completed"] if progress else False

    return render_template(
        "lesson.html",
        lesson=lesson,
        completed=completed
    )

@app.route("/complete/<int:lesson_id>", methods=["POST"])
def complete_lesson(lesson_id):
    if "user" not in session:
        return redirect("/login")

    supabase.table("progress").insert({
        "user_email": session["user"],
        "lesson_id": lesson_id,
        "completed": True
    }).execute()

    return redirect(f"/lesson/{lesson_id}")
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")

    user_email = session["user"]

    courses = supabase.table("courses").select("*").execute().data
    dashboard_data = []

    for course in courses:
        chapters = supabase.table("chapters") \
            .select("id") \
            .eq("course_id", course["id"]) \
            .execute().data

        chapter_ids = [ch["id"] for ch in chapters]

        if not chapter_ids:
            continue

        lessons = supabase.table("lessons") \
            .select("id") \
            .in_("chapter_id", chapter_ids) \
            .execute().data

        lesson_ids = [ls["id"] for ls in lessons]

        total_lessons = len(lesson_ids)
        if total_lessons == 0:
            continue

        completed = supabase.table("progress") \
            .select("lesson_id") \
            .eq("user_email", user_email) \
            .in_("lesson_id", lesson_ids) \
            .eq("completed", True) \
            .execute().data

        completed_count = len(completed)
        progress_percent = int((completed_count / total_lessons) * 100)

        dashboard_data.append({
            "course": course["name"],
            "completed": completed_count,
            "total": total_lessons,
            "progress": progress_percent
        })

    return render_template("dashboard.html", data=dashboard_data)
@app.route("/ask-ai/<int:lesson_id>", methods=["POST"])
def ask_ai(lesson_id):
    if "user" not in session:
        return redirect("/login")

    question = request.form["question"]

    # Fetch lesson
    lesson = supabase.table("lessons") \
        .select("*") \
        .eq("id", lesson_id) \
        .single() \
        .execute().data

    prompt = f"""
    You are a helpful teacher.

    Lesson content:
    {lesson['content']}

    Student question:
    {question}

    Explain clearly in simple words.
    """

    response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[
        {"role": "system", "content": "You are a helpful teacher."},
        {"role": "user", "content": prompt}
    ]
)

    ai_answer = response.choices[0].message.content


    # Fetch progress again
    progress = supabase.table("progress") \
        .select("*") \
        .eq("lesson_id", lesson_id) \
        .eq("user_email", session["user"]) \
        .execute().data

    completed = progress[0]["completed"] if progress else False

    return render_template(
        "lesson.html",
        lesson=lesson,
        completed=completed,
        ai_answer=ai_answer
    )

if __name__ == "__main__":
    app.run(debug=True)
