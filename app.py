from datetime import date, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash
from db import get_db_connection
import os
from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect, CSRFError

load_dotenv()
app = Flask(__name__)

app.secret_key = os.getenv("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY belum diatur di file .env!")

# Hardening Cookie Sesi
app.config["SESSION_COOKIE_HTTPONLY"] = True   # Cookie tidak bisa dibaca JavaScript (cegah pencurian via XSS)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"  # Perlindungan tambahan dari pengiriman cookie lintas-situs
app.config["SESSION_COOKIE_SECURE"] = os.getenv("FLASK_ENV") == "production"  # Wajib HTTPS saat sudah online

# Aktifkan proteksi CSRF secara global untuk seluruh request POST/PUT/DELETE
csrf = CSRFProtect(app)

# Filter agar angka 50000 tampil rapi jadi "Rp 50.000" di HTML
@app.template_filter("rupiah")
def format_rupiah(value):
    return f"Rp {int(value or 0):,}".replace(",", ".")

# Decorator pengunci halaman privat
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login dulu untuk mengakses area privat.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

# Helper hitung progres tahun 2027
def get_2027_progress():
    today = date.today()
    start_2027 = date(2027, 1, 1)
    end_2027 = date(2027, 12, 31)

    if today < start_2027:
        days_left = (start_2027 - today).days
        return 0, f"{days_left} hari lagi menuju 2027"
    elif today > end_2027:
        return 100, "2027 Tuntas!"
    else:
        day_of_year = (today - start_2027).days + 1
        percent = round((day_of_year / 365) * 100, 1)
        return percent, f"Hari ke-{day_of_year} dari 365"

# --- HALAMAN PUBLIK ---

# 1. Beranda (Editorial Bento)
@app.route("/")
def home():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Profil publik (tanpa password)
    cursor.execute("""
        SELECT full_name, headline, bio, linkedin_url, github_url, instagram_url
        FROM users LIMIT 1
    """)
    profile = cursor.fetchone()

    # Daftar skill (hanya nama dan target ke depan)
    cursor.execute("SELECT id, name, target_note FROM skills ORDER BY id ASC")
    skills = cursor.fetchall()

    # 3 sorotan portofolio terbaru
    cursor.execute("SELECT * FROM portfolios ORDER BY event_date DESC, id DESC LIMIT 3")
    recent_portfolios = cursor.fetchall()

    # Statistik workout & belajar (tanpa mengambil kolom reflection yang privat)
    cursor.execute("""
        SELECT
            SUM(CASE WHEN did_workout = 1 THEN 1 ELSE 0 END) AS total_workouts,
            SUM(study_minutes) AS total_study_minutes
        FROM daily_logs
    """)
    stat_row = cursor.fetchone()
    stats = {
        "total_workouts": int(stat_row["total_workouts"] or 0),
        "total_study_hours": round(int(stat_row["total_study_minutes"] or 0) / 60, 1)
    }

    # Data Heatmap 42 hari terakhir
    today = date.today()
    start_heat = today - timedelta(days=41)
    cursor.execute("""
        SELECT log_date, did_workout, study_minutes
        FROM daily_logs
        WHERE log_date >= %s
    """, (start_heat,))
    logs_by_date = {row["log_date"]: row for row in cursor.fetchall()}

    heatmap = []
    for i in range(42):
        d = start_heat + timedelta(days=i)
        log = logs_by_date.get(d)
        level = 0
        workout = False
        study = 0
        if log:
            workout = bool(log["did_workout"])
            study = int(log["study_minutes"] or 0)
            if workout and study >= 60:
                level = 3
            elif workout or study >= 60:
                level = 2
            elif study > 0:
                level = 1
        heatmap.append({
            "date": d.strftime("%d %b %Y"),
            "level": level,
            "workout": workout,
            "study": study
        })

    cursor.close()
    conn.close()

    year_progress, year_label = get_2027_progress()

    return render_template(
        "index.html",
        profile=profile,
        skills=skills,
        recent_portfolios=recent_portfolios,
        stats=stats,
        heatmap=heatmap,
        year_progress=year_progress,
        year_label=year_label
    )

# 2. Portofolio & Panggung
@app.route("/portfolio")
def portfolio():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM portfolios ORDER BY event_date DESC, id DESC")
    portfolios = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("portfolio.html", portfolios=portfolios)

# 3. Social & Activity
@app.route("/social")
def social():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM social_posts ORDER BY published_date DESC, id DESC")
    posts = cursor.fetchall()

    cursor.execute("""
        SELECT AVG(screen_time_minutes) AS avg_min, COUNT(*) AS total_days
        FROM daily_logs
        WHERE screen_time_minutes > 0
    """)
    st = cursor.fetchone()
    avg_screen_hours = round(float(st["avg_min"] or 0) / 60, 1)
    logged_days = int(st["total_days"] or 0)

    cursor.close()
    conn.close()
    return render_template(
        "social.html",
        posts=posts,
        avg_screen_hours=avg_screen_hours,
        logged_days=logged_days
    )

# --- HALAMAN PRIVAT (ADMIN) ---

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["full_name"] = user["full_name"]
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Username atau password salah.", "error")

    return render_template("login.html")

@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin_dashboard():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":
        log_date = request.form.get("log_date")
        did_workout = 1 if request.form.get("did_workout") else 0
        workout_note = request.form.get("workout_note") or None
        study_minutes = int(request.form.get("study_minutes") or 0)
        study_note = request.form.get("study_note") or None
        screen_time_minutes = int(request.form.get("screen_time_minutes") or 0)
        reflection = request.form.get("reflection") or None

        sql = """
            INSERT INTO daily_logs
                (log_date, did_workout, workout_note, study_minutes, study_note, screen_time_minutes, reflection)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                did_workout = VALUES(did_workout),
                workout_note = VALUES(workout_note),
                study_minutes = VALUES(study_minutes),
                study_note = VALUES(study_note),
                screen_time_minutes = VALUES(screen_time_minutes),
                reflection = VALUES(reflection)
        """
        cursor.execute(sql, (log_date, did_workout, workout_note, study_minutes, study_note, screen_time_minutes, reflection))
        conn.commit()
        cursor.close()
        conn.close()

        flash(f"Check-in untuk tanggal {log_date} berhasil disimpan!", "info")
        return redirect(url_for("admin_dashboard"))

    today_str = date.today().strftime("%Y-%m-%d")
    cursor.execute("SELECT * FROM daily_logs WHERE log_date = %s", (today_str,))
    today_log = cursor.fetchone()

    cursor.execute("SELECT * FROM daily_logs ORDER BY log_date DESC LIMIT 7")
    recent_logs = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "admin_dashboard.html",
        today_str=today_str,
        today_log=today_log,
        recent_logs=recent_logs
    )

@app.route("/admin/finance", methods=["GET", "POST"])
@login_required
def admin_finance():
    selected_month = request.args.get("month") or date.today().strftime("%Y-%m")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":
        trans_date = request.form.get("trans_date")
        trans_type = request.form.get("type")
        category = request.form.get("category")
        amount = int(request.form.get("amount") or 0)
        note = request.form.get("note") or None

        cursor.execute("""
            INSERT INTO finances (trans_date, type, category, amount, note)
            VALUES (%s, %s, %s, %s, %s)
        """, (trans_date, trans_type, category, amount, note))
        conn.commit()
        cursor.close()
        conn.close()

        flash("Transaksi berhasil dicatat!", "info")
        return redirect(url_for("admin_finance", month=trans_date[:7]))

    year, month = selected_month.split("-")
    cursor.execute("""
        SELECT * FROM finances
        WHERE YEAR(trans_date) = %s AND MONTH(trans_date) = %s
        ORDER BY trans_date DESC, id DESC
    """, (year, month))
    transactions = cursor.fetchall()

    income = sum(t["amount"] for t in transactions if t["type"] == "income")
    expense = sum(t["amount"] for t in transactions if t["type"] == "expense")
    saving = sum(t["amount"] for t in transactions if t["type"] == "saving")

    summary = {
        "income": income,
        "expense": expense,
        "saving": saving,
        "balance": income - expense - saving
    }

    cursor.close()
    conn.close()

    return render_template(
        "admin_finance.html",
        selected_month=selected_month,
        today_str=date.today().strftime("%Y-%m-%d"),
        transactions=transactions,
        summary=summary
    )

@app.route("/admin/finance/delete/<int:trans_id>", methods=["POST"])
@login_required
def delete_finance(trans_id):
    selected_month = request.args.get("month") or date.today().strftime("%Y-%m")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM finances WHERE id = %s", (trans_id,))
    conn.commit()
    cursor.close()
    conn.close()

    flash("Transaksi telah dihapus.", "info")
    return redirect(url_for("admin_finance", month=selected_month))

# Helper validasi URL agar aman dari tautan rusak atau skema javascript:
def is_safe_url(url):
    if not url:
        return True
    return url.startswith(("http://", "https://"))

# --- KELOLA KONTEN PUBLIK (LANGKAH 4B) ---

@app.route("/admin/content")
@login_required
def admin_content():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT full_name, headline, bio, linkedin_url, github_url, instagram_url
            FROM users WHERE id = %s
        """, (session["user_id"],))
        profile = cursor.fetchone()

        cursor.execute("SELECT id, name, target_note FROM skills ORDER BY id ASC")
        skills = cursor.fetchall()

        cursor.execute("SELECT * FROM portfolios ORDER BY event_date DESC, id DESC")
        portfolios = cursor.fetchall()

        cursor.execute("SELECT * FROM social_posts ORDER BY published_date DESC, id DESC")
        posts = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return render_template(
        "admin_content.html",
        profile=profile,
        skills=skills,
        portfolios=portfolios,
        posts=posts,
        today_str=date.today().strftime("%Y-%m-%d")
    )

# 1. Update Profil & Link Sosmed
@app.route("/admin/profile", methods=["POST"])
@login_required
def update_profile():
    full_name = (request.form.get("full_name") or "").strip()
    headline = (request.form.get("headline") or "").strip() or None
    bio = (request.form.get("bio") or "").strip() or None
    linkedin_url = (request.form.get("linkedin_url") or "").strip() or None
    github_url = (request.form.get("github_url") or "").strip() or None
    instagram_url = (request.form.get("instagram_url") or "").strip() or None

    if not full_name:
        flash("Nama lengkap tidak boleh kosong.", "error")
        return redirect(url_for("admin_content") + "#profil")

    for url in (linkedin_url, github_url, instagram_url):
        if not is_safe_url(url):
            flash("Link sosmed harus diawali dengan http:// atau https://.", "error")
            return redirect(url_for("admin_content") + "#profil")

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE users
            SET full_name = %s, headline = %s, bio = %s,
                linkedin_url = %s, github_url = %s, instagram_url = %s
            WHERE id = %s
        """, (full_name, headline, bio, linkedin_url, github_url, instagram_url, session["user_id"]))
        conn.commit()
        session["full_name"] = full_name
        flash("Profil publik berhasil diperbarui!", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#profil")

# 2. Tambah & Hapus Skill
@app.route("/admin/skills/add", methods=["POST"])
@login_required
def add_skill():
    name = (request.form.get("name") or "").strip()
    target_note = (request.form.get("target_note") or "").strip() or None

    if not name:
        flash("Nama skill wajib diisi.", "error")
        return redirect(url_for("admin_content") + "#skill")

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO skills (name, target_note) VALUES (%s, %s)", (name, target_note))
        conn.commit()
        flash(f"Skill '{name}' berhasil ditambahkan.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#skill")

@app.route("/admin/skills/delete/<int:skill_id>", methods=["POST"])
@login_required
def delete_skill(skill_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM skills WHERE id = %s", (skill_id,))
        conn.commit()
        flash("Skill telah dihapus.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#skill")

# 3. Tambah, Ubah Status & Hapus Portofolio
@app.route("/admin/portfolios/add", methods=["POST"])
@login_required
def add_portfolio():
    title = (request.form.get("title") or "").strip()
    item_type = request.form.get("type")
    status = request.form.get("status")
    event_or_tech = (request.form.get("event_or_tech") or "").strip() or None
    description = (request.form.get("description") or "").strip() or None
    link_url = (request.form.get("link_url") or "").strip() or None
    event_date = request.form.get("event_date") or None

    if not title:
        flash("Judul portofolio wajib diisi.", "error")
        return redirect(url_for("admin_content") + "#portofolio")

    if item_type not in ("tech_project", "speaking", "award") or status not in ("in_progress", "completed"):
        flash("Jenis atau status portofolio tidak valid.", "error")
        return redirect(url_for("admin_content") + "#portofolio")

    if not is_safe_url(link_url):
        flash("Link portofolio harus diawali dengan http:// atau https://.", "error")
        return redirect(url_for("admin_content") + "#portofolio")

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO portfolios (title, type, status, event_or_tech, description, link_url, event_date)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (title, item_type, status, event_or_tech, description, link_url, event_date))
        conn.commit()
        flash(f"Portofolio '{title}' berhasil ditambahkan.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#portofolio")

@app.route("/admin/portfolios/toggle/<int:portfolio_id>", methods=["POST"])
@login_required
def toggle_portfolio_status(portfolio_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE portfolios
            SET status = CASE WHEN status = 'completed' THEN 'in_progress' ELSE 'completed' END
            WHERE id = %s
        """, (portfolio_id,))
        conn.commit()
        flash("Status portofolio berhasil diubah.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#portofolio")

@app.route("/admin/portfolios/delete/<int:portfolio_id>", methods=["POST"])
@login_required
def delete_portfolio(portfolio_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM portfolios WHERE id = %s", (portfolio_id,))
        conn.commit()
        flash("Item portofolio telah dihapus.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#portofolio")

# 4. Tambah & Hapus Social Showcase
@app.route("/admin/social/add", methods=["POST"])
@login_required
def add_social():
    platform = (request.form.get("platform") or "").strip()
    title = (request.form.get("title") or "").strip()
    post_url = (request.form.get("post_url") or "").strip()
    published_date = request.form.get("published_date") or None

    if not platform or not title or not post_url:
        flash("Platform, judul, dan link unggahan wajib diisi.", "error")
        return redirect(url_for("admin_content") + "#social")

    if not is_safe_url(post_url):
        flash("Link unggahan harus diawali dengan http:// atau https://.", "error")
        return redirect(url_for("admin_content") + "#social")

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO social_posts (platform, title, post_url, published_date)
            VALUES (%s, %s, %s, %s)
        """, (platform, title, post_url, published_date))
        conn.commit()
        flash("Unggahan berhasil ditambahkan ke etalase.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#social")

@app.route("/admin/social/delete/<int:post_id>", methods=["POST"])
@login_required
def delete_social(post_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM social_posts WHERE id = %s", (post_id,))
        conn.commit()
        flash("Unggahan telah dihapus dari etalase.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_content") + "#social")

# --- HELPER OPPORTUNITY RADAR (LANGKAH 5) ---

OPP_CATEGORY_LABELS = {
    "beasiswa": "Beasiswa",
    "magang": "Magang IT",
    "mc_gig": "MC / Speaking",
    "lomba": "Lomba / Debat"
}

OPP_VALID_STATUSES = ("unread", "saved", "applied", "interview", "accepted", "rejected", "ignored")

def enrich_opportunity(opp, profile_corpus=None):
    """Hitung countdown deadline, urgensi, dan (khusus admin) skor kecocokan profil."""
    today = date.today()
    deadline = opp.get("deadline")

    opp["category_label"] = OPP_CATEGORY_LABELS.get(opp.get("category"), "Peluang")
    opp["is_expired"] = False
    urgency_score = 15

    if deadline is None:
        opp["deadline_label"] = "Tanpa Deadline"
        opp["urgency_badge"] = "neutral"
        urgency_score = 20
    else:
        days_left = (deadline - today).days
        if days_left < 0:
            opp["is_expired"] = True
            opp["deadline_label"] = "Ditutup"
            opp["urgency_badge"] = "expired"
            urgency_score = 0
        elif days_left == 0:
            opp["deadline_label"] = "Hari Terakhir!"
            opp["urgency_badge"] = "urgent"
            urgency_score = 70
        elif days_left <= 7:
            opp["deadline_label"] = f"Mendesak • {days_left} hari lagi"
            opp["urgency_badge"] = "urgent"
            urgency_score = 60
        elif days_left <= 30:
            opp["deadline_label"] = f"{days_left} hari lagi"
            opp["urgency_badge"] = "soon"
            urgency_score = 35
        else:
            opp["deadline_label"] = f"{days_left} hari lagi"
            opp["urgency_badge"] = "safe"
            urgency_score = 15

    # Analisis kecocokan profil hanya dijalankan jika profile_corpus diberikan (khusus Admin)
    if profile_corpus is not None:
        raw_keywords = opp.get("keywords") or ""
        keyword_list = [k.strip() for k in raw_keywords.split(",") if k.strip()]
        matched = [k for k in keyword_list if k.lower() in profile_corpus]
        missing = [k for k in keyword_list if k.lower() not in profile_corpus]

        opp["matched_keywords"] = matched
        opp["missing_keywords"] = missing
        opp["match_percent"] = round((len(matched) / len(keyword_list)) * 100) if keyword_list else None

        match_score = round((opp["match_percent"] or 0) * 0.4)
        opp["total_score"] = urgency_score + match_score

        status = opp.get("status", "unread")
        if opp["is_expired"]:
            opp["recommendation"] = "Deadline sudah lewat. Ubah status ke Diabaikan atau hapus jika tidak diperlukan."
        elif status == "accepted":
            opp["recommendation"] = "Selamat! Jangan lupa catat pencapaian ini di Portofolio Publik."
        elif status == "interview":
            opp["recommendation"] = "Fokus persiapan wawancara dan review ulang proyek relevan di portofoliomu."
        elif status == "applied":
            opp["recommendation"] = "Sudah mendaftar — pantau email/grup pengumuman secara berkala."
        elif status in ("rejected", "ignored"):
            opp["recommendation"] = "Tersimpan sebagai arsip evaluasi untuk peluang berikutnya."
        elif opp["match_percent"] is not None:
            if opp["match_percent"] >= 60 and opp["urgency_badge"] == "urgent":
                opp["recommendation"] = "Prioritas utama! Cocok dengan profilmu dan deadline mepet — segera daftar."
            elif opp["match_percent"] >= 60:
                opp["recommendation"] = "Sangat relevan dengan skill & portofoliomu saat ini — layak jadi target utama."
            elif opp["match_percent"] > 0:
                opp["recommendation"] = f"Cukup cocok, tetapi perlu lengkapi persiapan di: {', '.join(missing[:3])}."
            else:
                opp["recommendation"] = f"Belum ada kata kunci yang cocok. Pertimbangkan belajar: {', '.join(missing[:3])}."
        else:
            if opp["urgency_badge"] == "urgent":
                opp["recommendation"] = "Deadline tinggal sebentar — segera cek syarat pendaftaran."
            else:
                opp["recommendation"] = "Tambahkan kata kunci syarat agar sistem bisa menghitung kecocokan profilmu."

    return opp


# --- HALAMAN PUBLIK: PAPAN PELUANG ---

@app.route("/opportunities")
def public_opportunities():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Sengaja HANYA mengambil kolom publik (tanpa status, keywords, private_note)
        cursor.execute("""
            SELECT id, title, category, source_name, url, deadline, summary, created_at
            FROM opportunities
            WHERE is_public = 1
        """)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    opportunities = [enrich_opportunity(row) for row in rows]
    opportunities.sort(key=lambda o: (o["is_expired"], o["deadline"] or date.max, -o["id"]))

    return render_template("opportunities.html", opportunities=opportunities)


# --- HALAMAN PRIVAT: OPPORTUNITY RADAR ---

@app.route("/admin/opportunities")
@login_required
def admin_opportunities():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Bangun korpus profil dari skill & portofolio milik pengguna
        cursor.execute("SELECT name, target_note FROM skills")
        skills = cursor.fetchall()
        cursor.execute("SELECT title, event_or_tech, type FROM portfolios")
        portfolios = cursor.fetchall()

        corpus_parts = []
        for s in skills:
            corpus_parts.extend([s.get("name") or "", s.get("target_note") or ""])
        for p in portfolios:
            corpus_parts.extend([p.get("title") or "", p.get("event_or_tech") or "", p.get("type") or ""])
        profile_corpus = " ".join(corpus_parts).lower()

        cursor.execute("SELECT * FROM opportunities")
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    opportunities = [enrich_opportunity(row, profile_corpus=profile_corpus) for row in rows]
    opportunities.sort(
        key=lambda o: (
            o["is_expired"] or o["status"] in ("ignored", "rejected"),
            -o["total_score"],
            o["deadline"] or date.max
        )
    )

    metrics = {
        "active": sum(1 for o in opportunities if not o["is_expired"] and o["status"] not in ("ignored", "rejected")),
        "urgent": sum(1 for o in opportunities if o["urgency_badge"] == "urgent" and o["status"] not in ("applied", "interview", "accepted", "rejected", "ignored")),
        "applied": sum(1 for o in opportunities if o["status"] in ("applied", "interview", "accepted")),
        "public": sum(1 for o in opportunities if o["is_public"])
    }

    return render_template("admin_opportunities.html", opportunities=opportunities, metrics=metrics)

@app.route("/admin/opportunities/add", methods=["POST"])
@login_required
def add_opportunity():
    title = (request.form.get("title") or "").strip()
    category = request.form.get("category")
    source_name = (request.form.get("source_name") or "").strip() or None
    url, ok_url = normalize_url(request.form.get("url"))
    deadline = request.form.get("deadline") or None
    status = request.form.get("status") or "unread"
    is_public = 1 if request.form.get("is_public") else 0
    summary = (request.form.get("summary") or "").strip() or None
    keywords = (request.form.get("keywords") or "").strip() or None
    private_note = (request.form.get("private_note") or "").strip() or None

    if not title:
        flash("Judul peluang wajib diisi.", "error")
        return redirect(url_for("admin_opportunities"))

    if category not in OPP_CATEGORY_LABELS or status not in OPP_VALID_STATUSES:
        flash("Kategori atau status peluang tidak valid.", "error")
        return redirect(url_for("admin_opportunities"))

    if not url or not ok_url:
        flash("Link info/pendaftaran wajib diisi dengan format URL yang valid.", "error")
        return redirect(url_for("admin_opportunities"))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO opportunities
                (title, category, source_name, url, deadline, status, is_public, summary, keywords, private_note)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (title, category, source_name, url, deadline, status, is_public, summary, keywords, private_note))
        conn.commit()
        flash(f"Peluang '{title}' berhasil ditambahkan ke Radar.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_opportunities"))

@app.route("/admin/opportunities/status/<int:opp_id>", methods=["POST"])
@login_required
def update_opportunity_status(opp_id):
    new_status = request.form.get("status")
    if new_status not in OPP_VALID_STATUSES:
        flash("Status tidak valid.", "error")
        return redirect(url_for("admin_opportunities"))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE opportunities SET status = %s WHERE id = %s", (new_status, opp_id))
        conn.commit()
        flash("Status lamaran berhasil diperbarui.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_opportunities"))

@app.route("/admin/opportunities/toggle-public/<int:opp_id>", methods=["POST"])
@login_required
def toggle_opportunity_public(opp_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE opportunities
            SET is_public = CASE WHEN is_public = 1 THEN 0 ELSE 1 END
            WHERE id = %s
        """, (opp_id,))
        conn.commit()
        flash("Visibilitas peluang berhasil diubah.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_opportunities"))

@app.route("/admin/opportunities/delete/<int:opp_id>", methods=["POST"])
@login_required
def delete_opportunity(opp_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM opportunities WHERE id = %s", (opp_id,))
        conn.commit()
        flash("Peluang telah dihapus dari Radar.", "info")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("admin_opportunities"))

@app.route("/logout")
def logout():
    session.clear()
    flash("Kamu sudah berhasil logout.", "info")
    return redirect(url_for("login"))

# --- CUSTOM ERROR HANDLERS (LANGKAH 6) ---

@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html"), 404

@app.errorhandler(500)
def internal_server_error(e):
    return render_template("500.html"), 500

@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    flash("Sesi form kedaluwarsa atau token keamanan tidak valid. Silakan coba kirim ulang.", "error")
    return redirect(request.referrer or url_for("index"))

if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "False").lower() == "true"
    app.run(debug=debug_mode)