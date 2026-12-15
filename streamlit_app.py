"""
SWER SOCIAL 4.0 — Instagram va Threads uslubidagi ijtimoiy tarmoq.
Bir fayl: streamlit_app.py | Standart Streamlit + SQLite + custom CSS.
Ishga tushirish:  streamlit run streamlit_app.py
"""

import html
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

import streamlit as st

# SOZLAMALAR
st.set_page_config(
    page_title="SWER SOCIAL",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE_DIR, "swer_social_30.db")      # eski baza nomi saqlanadi
UPLOAD_NAME = "swer_uploads"
UPLOAD_DIR = os.path.join(BASE_DIR, UPLOAD_NAME)
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_EXT = [".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm"]
MAX_FILE_MB = 50

# Sahifalar: (nomi, ikonka, qisqa kalit)
NAV = [
    ("Bosh sahifa", "🏠", "home"),
    ("Qidiruv", "🔍", "search"),
    ("Yangi post", "➕", "new"),
    ("Xabarlar", "💬", "chats"),
    ("Bildirishnomalar", "🔔", "notif"),
    ("Profil", "👤", "profile"),
]

DEFAULTS = {
    "user_id": None,
    "page": "Bosh sahifa",
    "profile_id": None,
    "chat_with": None,
    "post_nonce": 0,
    "feed_mode": "Siz uchun",
}

# BAZA (mavjud jadval tuzilmasi + xavfsiz migratsiya)
@contextmanager
def conn():
    db = sqlite3.connect(DB, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
        db.commit()
    finally:
        db.close()

def ensure_column(db, table, column, definition):
    """Ustun mavjud bo'lmasa, xavfsiz ALTER TABLE qiladi (eski ma'lumot saqlanadi)."""
    cols = [r["name"] for r in db.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

def init_db():
    with conn() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                bio TEXT DEFAULT '',
                avatar TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS posts(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT DEFAULT '',
                media TEXT DEFAULT '',
                media_type TEXT DEFAULT '',
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS likes(
                user_id INTEGER,
                post_id INTEGER,
                UNIQUE(user_id, post_id)
            );

            CREATE TABLE IF NOT EXISTS comments(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                post_id INTEGER,
                text TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS follows(
                follower_id INTEGER,
                following_id INTEGER,
                UNIQUE(follower_id, following_id)
            );

            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER,
                receiver_id INTEGER,
                text TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS notifications(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                message TEXT,
                seen INTEGER DEFAULT 0,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS stories(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                media TEXT,
                media_type TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        # Xabarlar uchun "o'qilgan" belgisi. Eski bazada bo'lmasa qo'shiladi.
        ensure_column(db, "messages", "seen", "INTEGER DEFAULT 0")

# YORDAMCHI FUNKSIYALAR
def make_password(password):
    """Parolni tuz + PBKDF2-SHA256 hash ko'rinishida saqlaydi."""
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 150000).hex()
    return salt + "$" + hashed

def check_password(password, saved):
    """Kiritilgan parolni saqlangan hash bilan tekshiradi."""
    try:
        salt, old_hash = saved.split("$")
        new_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 150000).hex()
        return secrets.compare_digest(new_hash, old_hash)
    except Exception:
        return False

def get_user(user_id):
    with conn() as db:
        return db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()

def notify(user_id, message):
    with conn() as db:
        db.execute("INSERT INTO notifications(user_id, message) VALUES(?,?)", (user_id, message))

def media_path(path):
    """Faylning mavjud to'liq yo'lini qaytaradi (eski nisbiy yo'llar ham ishlaydi)."""
    if not path:
        return None
    if os.path.exists(path):
        return path
    alt = os.path.join(BASE_DIR, path)
    return alt if os.path.exists(alt) else None

def save_upload(file):
    """Yuklangan faylni swer_uploads papkasiga saqlaydi. (yo'l, tur) qaytaradi."""
    if not file:
        return "", ""
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in ALLOWED_EXT or file.size > MAX_FILE_MB * 1024 * 1024:
        st.error("Fayl turi noto'g'ri yoki hajmi 50 MB dan katta.")
        return "", ""
    name = secrets.token_hex(12) + ext
    with open(os.path.join(UPLOAD_DIR, name), "wb") as f:
        f.write(file.getbuffer())
    kind = "video" if ext in (".mp4", ".mov", ".webm") else "image"
    return UPLOAD_NAME + "/" + name, kind

def time_ago(ts):
    """Vaqtni o'zbekcha nisbiy ko'rinishga o'giradi: '5 daqiqa oldin'."""
    try:
        dt = datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(ts or "")
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    sec = max(0, int((now_utc - dt).total_seconds()))
    if sec < 60:
        return "hozir"
    if sec < 3600:
        return f"{sec // 60} daqiqa oldin"
    if sec < 86400:
        return f"{sec // 3600} soat oldin"
    if sec < 7 * 86400:
        return f"{sec // 86400} kun oldin"
    return dt.strftime("%d.%m.%Y")

def followers_count(uid):
    with conn() as db:
        return db.execute("SELECT COUNT(*) FROM follows WHERE following_id=?", (uid,)).fetchone()[0]

def following_count(uid):
    with conn() as db:
        return db.execute("SELECT COUNT(*) FROM follows WHERE follower_id=?", (uid,)).fetchone()[0]

def is_following(my_id, other_id):
    with conn() as db:
        return (
            db.execute(
                "SELECT 1 FROM follows WHERE follower_id=? AND following_id=?",
                (my_id, other_id),
            ).fetchone()
            is not None
        )

def go(page, **extra):
    """Sahifani almashtiradi va ilovani qayta ishga tushiradi."""
    st.session_state.page = page
    for k, v in extra.items():
        st.session_state[k] = v
    st.rerun()

def logout():
    for k in ("user_id", "profile_id", "chat_with"):
        st.session_state[k] = None
    st.session_state.page = "Bosh sahifa"
    st.rerun()

# SQL yordamchilari
POST_SELECT = """SELECT posts.*, users.username, users.avatar
                 FROM posts JOIN users ON users.id = posts.user_id"""

STORY_SELECT = """SELECT stories.*, users.username, users.avatar
                  FROM stories JOIN users ON users.id = stories.user_id"""

def fetch_posts(where="", params=(), limit=50, order="posts.id DESC"):
    with conn() as db:
        return db.execute(
            f"{POST_SELECT} {where} ORDER BY {order} LIMIT {int(limit)}", params
        ).fetchall()

def fetch_post(post_id):
    with conn() as db:
        return db.execute(f"{POST_SELECT} WHERE posts.id=?", (post_id,)).fetchone()

def delete_post(post_id, my_id):
    """Faqat o'z postini o'chirish mumkin."""
    with conn() as db:
        db.execute("DELETE FROM likes WHERE post_id=?", (post_id,))
        db.execute("DELETE FROM comments WHERE post_id=?", (post_id,))
        db.execute("DELETE FROM posts WHERE id=? AND user_id=?", (post_id, my_id))

def toggle_like(post_id, author_id, my_id, my_name):
    with conn() as db:
        exists = db.execute(
            "SELECT 1 FROM likes WHERE user_id=? AND post_id=?", (my_id, post_id)
        ).fetchone()
        if exists:
            db.execute("DELETE FROM likes WHERE user_id=? AND post_id=?", (my_id, post_id))
        else:
            db.execute("INSERT OR IGNORE INTO likes(user_id, post_id) VALUES(?,?)", (my_id, post_id))
    if not exists and author_id != my_id:
        notify(author_id, f"@{my_name} postingizga layk bosdi.")

def add_comment(post_id, text, author_id, my_id, my_name):
    with conn() as db:
        db.execute(
            "INSERT INTO comments(user_id, post_id, text) VALUES(?,?,?)",
            (my_id, post_id, text),
        )
    if author_id != my_id:
        notify(author_id, f"@{my_name} postingizga izoh yozdi.")

def notif_icon(message):
    m = (message or "").lower()
    if "layk" in m:
        return "❤️"
    if "izoh" in m:
        return "💬"
    if "xabar" in m:
        return "✉️"
    if "obuna" in m or "kuzat" in m:
        return "👤"
    return "🔔"

# CUSTOM CSS — Threads (qora) + Instagram (stories, kartochkalar, grid)
CSS = """
<style>@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap'); :root{--bg:#090909;--card:#141414;--card2:#1b1b1b;--line:#262626;--line2:#333;--text:#f5f5f5;--muted:#8e8e93;--accent:#8b5cf6;--grad:linear-gradient(135deg,#f58529 0%,#dd2a7b 50%,#8134af 100%)}
html, body, .stApp, [class*="css"]{font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}
.stApp{background:radial-gradient(1100px 520px at 50% -220px, rgba(129,52,175,.22) 0%, rgba(9,9,9,0) 60%), #090909 !important;color:var(--text)}
[data-testid="stAppViewContainer"]{background:transparent}
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer, [data-testid="stSidebar"], [data-testid="collapsedControl"]{display:none !important}
.block-container{max-width:820px;padding:0 16px 120px 16px !important}
div[class*="st-key-ctopbar_"]{position:sticky;top:0;z-index:1000;background:rgba(9,9,9,.82);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border-bottom:1px solid var(--line);margin:0 -16px 14px -16px;padding:10px 16px;gap:.25rem}
div[class*="st-key-ctopbar_"] [data-testid="stHorizontalBlock"]{gap:.35rem;align-items:center}
.brand{font-size:21px;letter-spacing:-.5px;color:#fff;white-space:nowrap}
.brand b{font-weight:800}
.brand span{font-weight:600;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.st-key-top_bell button, .st-key-top_new button, .st-key-top_out button{background:transparent !important;border:none !important;color:var(--text) !important;font-size:16px;padding:6px 8px !important;min-height:38px}
.st-key-top_bell button:hover, .st-key-top_new button:hover, .st-key-top_out button:hover{background:#1c1c1c !important}
div[class*="st-key-csidenav_"]{position:sticky;top:78px;gap:.3rem}
.nav-title{color:var(--muted);font-size:11px;font-weight:700;letter-spacing:1.2px;padding:4px 6px;margin-bottom:4px}
div[class*="st-key-csidenav_"] .stButton button{justify-content:flex-start;text-align:left;font-size:14px;padding:10px 14px;background:transparent !important;border:1px solid transparent !important}
div[class*="st-key-csidenav_"] .stButton button:hover{background:#161616 !important;border-color:var(--line) !important}
div[class*="st-key-csidenav_"] .stButton button>div:first-child{justify-content:flex-start !important;width:100%}
.me-chip{display:flex;align-items:center;gap:8px;padding:9px 12px;margin:2px 0 6px 0;background:var(--card);border:1px solid var(--line);border-radius:14px;font-weight:600;font-size:13px;line-height:1.2}
div[class*="st-key-csidenav_"] [data-testid="stMarkdownContainer"], div[class*="st-key-cprofile_"] [data-testid="stMarkdownContainer"]{margin-bottom:0 !important}
div[class*="st-key-cprofile_"], div[class*="st-key-csidenav_"]{gap:.45rem}
.me-chip .dot{width:8px;height:8px;border-radius:50%;background:#22c55e;box-shadow:0 0 8px #22c55e}
div[class*="st-key-cbottomnav_"]{display:none;position:fixed;bottom:0;left:0;right:0;z-index:1200;background:rgba(12,12,12,.94);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border-top:1px solid var(--line);padding:6px 6px calc(6px + env(safe-area-inset-bottom));gap:0}
div[class*="st-key-cbottomnav_"] [data-testid="stHorizontalBlock"]{gap:2px}
div[class*="st-key-cbottomnav_"] .stButton button{width:100%;font-size:11px;padding:8px 2px;min-height:44px;border-radius:14px;background:transparent !important;border:none !important;color:var(--muted) !important}
div[class*="st-key-cbottomnav_"] .stButton button[kind="primary"]{background:rgba(255,255,255,.08) !important;color:#fff !important;border:none !important}
div[class*="st-key-cbottomnav_"] button[kind="primary"] p, div[class*="st-key-cbottomnav_"] button[kind="primary"] span{color:#fff !important}
div[data-testid="stButton"]>button, div[data-testid="stFormSubmitButton"]>button, div[data-testid="stButton"] button[kind="secondary"], button[kind="secondary"]{border-radius:999px;background:#161616 !important;color:var(--text) !important;border:1px solid var(--line) !important;font-weight:600;font-size:14px;transition:all .15s ease}
div[data-testid="stButton"]>button:hover, div[data-testid="stFormSubmitButton"]>button:hover, button[kind="secondary"]:hover{border-color:#4a4a4a !important;background:#1f1f1f !important;color:#fff !important}
div[data-testid="stForm"]{border:1px solid var(--line) !important;border-radius:18px !important;background:#0f0f0f !important;padding:12px !important}
div[data-testid="stButton"]>button[kind="primary"], div[data-testid="stFormSubmitButton"]>button[kind="primary"], button[kind="primary"], button[kind="primaryFormSubmit"]{background:#f5f5f5 !important;color:#0a0a0a !important;border:1px solid #f5f5f5 !important}
div[data-testid="stButton"]>button[kind="primary"]:hover, div[data-testid="stFormSubmitButton"]>button[kind="primary"]:hover, button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover{background:#ffffff !important;color:#000 !important;border-color:#fff !important}
button[kind="primary"] p, button[kind="primaryFormSubmit"] p, button[kind="primary"] span, button[kind="primaryFormSubmit"] span{color:#0a0a0a !important}
div[data-testid="stButton"]>button:focus:not(:active){border-color:var(--accent);color:var(--text)}
[data-testid="stWidgetLabel"] p{color:var(--muted) !important;font-size:13px;font-weight:500}
div[data-testid="stTextInputRootElement"]>div, div[data-testid="stTextAreaRootElement"]>div{background:transparent !important}
div[data-testid="stTextInputRootElement"]:focus-within, div[data-testid="stTextAreaRootElement"]:focus-within{border-color:#7c5cff !important;box-shadow:0 0 0 3px rgba(124,92,255,.16)}
div[data-baseweb="popover"] ul{background:#161616 !important;border:1px solid var(--line) !important}
div[data-baseweb="popover"] li{color:var(--text) !important}
div[data-baseweb="popover"] li:hover{background:#232323 !important}
[data-testid="stFileUploaderDropzone"]{background:#111111 !important;border:1px dashed #333 !important;border-radius:16px !important;padding:14px !important}
[data-testid="stFileUploaderDropzone"] button{background:#232323 !important;color:#fff !important;border-radius:999px !important;border:1px solid #333 !important}
button[data-baseweb="tab"]{color:var(--muted);font-weight:600}
button[data-baseweb="tab"][aria-selected="true"]{color:#fff}
div[data-baseweb="tab-highlight"]{background:var(--grad) !important;height:2px}
div[data-baseweb="tab-border"]{background:var(--line) !important}
div[data-testid="stRadio"] [role="radiogroup"], div[data-testid="stRadioGroup"]{gap:8px;flex-wrap:wrap}
div[data-testid="stRadioGroup"]>div{background:#161616;border:1px solid var(--line);border-radius:999px}
div[data-testid="stRadioGroup"]>div[data-selected="true"]{background:#f5f5f5;border-color:#f5f5f5}
div[data-testid="stRadioGroup"]>div[data-selected="true"] p{color:#0a0a0a !important;font-weight:700}
div[data-testid="stRadioGroup"] label[data-testid="stRadioOption"]{padding:4px 14px;margin:0}
div[data-testid="stRadioGroup"] label[data-testid="stRadioOption"]>div>div:first-child{display:none}
div[data-testid="stDialog"]>div, div[role="dialog"]{background:#141414 !important;border:1px solid var(--line) !important;border-radius:24px !important;color:var(--text) !important}
div[data-testid="stDialog"] section[role="dialog"]{background:transparent !important;color:var(--text) !important}
div[data-testid="stDialog"] h2, div[data-testid="stDialog"] h3{color:#fff !important}
div[data-testid="stDialog"] button[aria-label="Close"]{color:#fff !important}
div[data-testid="stDialog"] [data-testid="stMarkdownContainer"], div[data-testid="stDialog"] b{color:var(--text) !important}
div[class*="st-key-cpost_"], div[class*="st-key-cprofile_"], div[class*="st-key-ccompose_"]{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:14px 16px 12px;gap:.55rem}
div[class*="st-key-cstories_"]{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:12px 14px;gap:.4rem}
div[class*="st-key-ccomposebar_"] button{background:#141414 !important;border:1px solid var(--line) !important;color:var(--muted) !important;justify-content:flex-start;padding:12px 18px !important;font-weight:500}
div[class*="st-key-cav_"] [data-testid="stImage"] img{width:44px !important;height:44px !important;max-width:none !important;border-radius:50% !important;object-fit:cover;border:2px solid #2a2a2a}
div[class*="st-key-cavlg_"] [data-testid="stImage"] img{width:96px !important;height:96px !important;max-width:none !important;border-radius:50% !important;object-fit:cover;border:3px solid transparent;background:linear-gradient(#141414,#141414) padding-box, var(--grad) border-box}
div[class*="st-key-cstoryav_"] [data-testid="stImage"] img{width:60px !important;height:60px !important;max-width:none !important;border-radius:50% !important;object-fit:cover;padding:2px;border:2px solid transparent;background:linear-gradient(#141414,#141414) padding-box, var(--grad) border-box}
div[class*="st-key-cstoryav_"] [data-testid="stImage"]{display:flex;justify-content:center}
.avatar-fallback{display:flex;align-items:center;justify-content:center;border-radius:50%;background:var(--grad);color:#fff;font-weight:800;flex-shrink:0}
.avatar-fallback.sm{width:44px;height:44px;font-size:17px}
.avatar-fallback.story{width:56px;height:56px;font-size:20px}
.avatar-fallback.lg{width:96px;height:96px;font-size:36px}
.story-ring{width:66px;height:66px;border-radius:50%;padding:3px;background:var(--grad);display:flex;align-items:center;justify-content:center;margin:0 auto 2px auto}
.story-ring .avatar-fallback{width:56px;height:56px;border:2px solid var(--card)}
div[class*="st-key-cpost_"] [data-testid="stImage"] img{border-radius:16px}
div[class*="st-key-cpost_"] [data-testid="stVideo"] video{border-radius:16px}
.post-text{font-size:15px;line-height:1.55;color:#f0f0f0;word-break:break-word}
.cmt-list{background:#101010;border:1px solid var(--line);border-radius:14px;padding:10px 12px;display:flex;flex-direction:column;gap:7px}
.cmt{font-size:13.5px;line-height:1.4;color:#e6e6e6;word-break:break-word}
.cmt b{color:#fff;margin-right:4px}
.cmt-empty{padding:2px 4px}
div[class*="st-key-cul_"] button{background:transparent !important;border:none !important;padding:0 !important;min-height:0 !important;height:auto !important;color:var(--text) !important;font-weight:700 !important;font-size:15px !important;justify-content:flex-start !important}
div[class*="st-key-cul_"] button:hover{color:#c7b8ff !important;background:transparent !important}
div[class*="st-key-cul_"] button p{font-weight:700}
div[class*="st-key-act"] .stButton button{font-size:13px;padding:6px 8px;min-height:38px;background:#1a1a1a !important}
div[class*="st-key-cpost_"] [data-testid="stPopover"] button{background:transparent !important;border:none !important;color:var(--muted) !important;font-size:20px;padding:0 6px !important;min-height:0 !important;line-height:1}
div[class*="st-key-cstory_"]{align-items:center;gap:4px}
div[class*="st-key-cstory_"] .stButton button{background:transparent !important;border:none !important;padding:0 2px !important;font-size:11px !important;font-weight:500;color:var(--muted) !important;max-width:100%;min-height:0 !important}
div[class*="st-key-cstory_"] .stButton button p{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sec-title{font-size:14px;font-weight:700;color:#fff}
.page-title{font-size:24px;font-weight:800;letter-spacing:-.4px;margin:4px 0 6px 0;color:#fff}
.page-title.small{font-size:15px;margin-top:10px}
.muted{color:var(--muted)}
.tiny{font-size:12px}
.divider{height:1px;background:var(--line);margin:6px 0}
.empty{text-align:center;color:var(--muted);padding:34px 14px;font-size:14px;background:var(--card);border:1px dashed var(--line2);border-radius:20px}
.pf-name{font-size:20px;font-weight:800;color:#fff;margin-bottom:6px;letter-spacing:-.3px}
.stats{display:flex;gap:22px;margin:6px 0 8px 0}
.stats>div{display:flex;flex-direction:column;align-items:center}
.stats b{font-size:17px;font-weight:800;color:#fff}
.stats span{font-size:12px;color:var(--muted)}
.pf-bio{font-size:14px;line-height:1.45;color:#e2e2e2;word-break:break-word}
div[class*="st-key-ctile_"]{background:#141414;border:1px solid var(--line);border-radius:14px;overflow:hidden;gap:0;padding:0}
div[class*="st-key-ctile_"] [data-testid="stImage"] img{width:100% !important;aspect-ratio:1 / 1;object-fit:cover;border-radius:0 !important}
div[class*="st-key-ctile_"] .stButton button{border-radius:0 !important;border:none !important;border-top:1px solid var(--line) !important;background:#181818 !important;font-size:12px !important;padding:5px 4px !important;min-height:30px !important;color:var(--muted) !important;width:100%}
div[class*="st-key-ctile_"] .stButton button:hover{color:#fff !important;background:#1f1f1f !important}
.tile-text{aspect-ratio:1 / 1;display:flex;align-items:center;justify-content:center;text-align:center;padding:12px;font-size:13px;line-height:1.4;color:#dcdcdc;background:linear-gradient(135deg,#1d1830,#151515);word-break:break-word;overflow:hidden}
.tile-ph{aspect-ratio:1 / 1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;font-size:30px;color:#fff;background:linear-gradient(135deg,#2a1a3a,#151515)}
.tile-ph span{font-size:12px;color:var(--muted)}
div[class*="st-key-cperson_"]{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:10px 14px;gap:.2rem}
div[class*="st-key-cchat_"]{flex-direction:row !important;align-items:center;justify-content:space-between;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:12px 14px;gap:.5rem}
.chat-title{font-size:18px;font-weight:800;color:#fff}
.chatbox{background:#101010;border:1px solid var(--line);border-radius:20px;padding:14px;display:flex;flex-direction:column;gap:6px;max-height:52vh;overflow-y:auto}
.msg{display:flex}
.msg.me{justify-content:flex-end}
.bubble{max-width:78%;padding:9px 13px;border-radius:18px 18px 18px 6px;background:#1e1e1e;color:#f0f0f0;font-size:14px;line-height:1.4;word-break:break-word}
.bubble.me{border-radius:18px 18px 6px 18px;background:var(--grad);color:#fff}
.notif{display:flex;gap:12px;align-items:center;padding:12px 14px;margin-bottom:8px;background:var(--card);border:1px solid var(--line);border-radius:16px}
.notif.unread{background:#191627;border-color:#332b5c}
.notif-ic{width:40px;height:40px;border-radius:50%;background:#1f1f1f;display:flex;align-items:center;justify-content:center;font-size:18px;flex-shrink:0}
.notif.unread .notif-ic{background:#2a2350}
.notif-txt{font-size:14px;color:#f2f2f2;line-height:1.35}
div[class*="st-key-cauthwrap_"]{padding-top:26px}
.auth-hero{text-align:center;margin-bottom:22px}
.auth-logo{width:68px;height:68px;border-radius:22px;margin:0 auto 12px auto;display:flex;align-items:center;justify-content:center;font-size:34px;background:var(--grad);box-shadow:0 12px 40px rgba(221,42,123,.35)}
.auth-hero h1{font-size:30px;font-weight:800;letter-spacing:-1px;color:#fff;margin:0}
.auth-hero h1 span{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.auth-hero p{color:var(--muted);font-size:14px;margin-top:6px}
div[class*="st-key-cauth_"]{background:var(--card);border:1px solid var(--line);border-radius:26px;padding:20px 22px 22px 22px;max-width:430px;margin:0 auto;gap:.6rem}
@media (max-width: 900px){div[class*="st-key-csidenav_"]{display:none !important}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-csidenav_"])>div[data-testid="stColumn"]:has(div[class*="st-key-csidenav_"]){display:none !important}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-csidenav_"])>div[data-testid="stColumn"]:not(:has(div[class*="st-key-csidenav_"])){flex:1 1 100% !important;width:100% !important;max-width:100% !important;min-width:0 !important}
div[class*="st-key-cstories_"] .stButton button{padding:6px 6px !important;font-size:12px !important}
div[class*="st-key-cbottomnav_"]{display:flex !important}
.st-key-top_new button{display:none}
div[class*="st-key-ctopbar_"]{padding:8px 12px;margin:0 -12px 12px -12px}
.block-container{padding:0 12px 110px 12px !important}
.page-title{font-size:21px}
.stats{gap:16px}
div[class*="st-key-cpost_"], div[class*="st-key-cprofile_"]{padding:12px 12px 10px;border-radius:20px}
.bubble{max-width:86%}
.auth-hero h1{font-size:26px}}
@media (max-width: 640px){div[data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:6px !important}
div[data-testid="stHorizontalBlock"]>div[data-testid="stColumn"]{min-width:0 !important}
div[class*="st-key-cstoryav_"] [data-testid="stImage"] img{width:44px !important;height:44px !important;padding:1px;border-width:1.5px !important}
.story-ring{width:46px;height:46px;padding:2px}
.story-ring .avatar-fallback{width:38px;height:38px;font-size:15px}
div[class*="st-key-cstory_"] .stButton{min-width:0}
div[class*="st-key-cavlg_"] [data-testid="stImage"] img{width:74px !important;height:74px !important}
.avatar-fallback.lg{width:74px;height:74px;font-size:28px}
.pf-name{font-size:17px}
.stats{gap:10px}
.stats b{font-size:15px}
.stats span{font-size:11px}
div[class*="st-key-cbottomnav_"] [data-testid="stHorizontalBlock"]{gap:0 !important}
div[class*="st-key-cbottomnav_"] .stButton button{font-size:10px !important;padding:8px 0 !important;min-height:42px !important}
div[class*="st-key-cbottomnav_"] .stButton button p{white-space:nowrap}
div[class*="st-key-cpost_"] .stButton button{font-size:12px !important;padding:6px 4px !important}
.brand{font-size:18px}
div[class*="st-key-ctopbar_"] [data-testid="stHorizontalBlock"]{gap:2px !important}}
@media (min-width: 901px){div[class*="st-key-cbottomnav_"]{display:none !important}}
"""

def md(s):
    st.markdown(s, unsafe_allow_html=True)


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)

# KOMPONENTLAR
def avatar_html(username, css="sm"):
    initial = (username or "?")[:1].upper()
    return f'<div class="avatar-fallback {css}">{html.escape(initial)}</div>'

def render_avatar(user, key, big=False):
    p = media_path(user["avatar"]) if user["avatar"] else None
    if p:
        if big:
            with st.container(key=f"cavlg_{key}"):
                st.image(p, width=96)
        else:
            with st.container(key=f"cav_{key}"):
                st.image(p, width=44)
    else:
        md(avatar_html(user["username"], "lg" if big else "sm"))

def render_topbar(me):
    my_id = me["id"]
    with conn() as db:
        n_notif = db.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id=? AND seen=0", (my_id,)
        ).fetchone()[0]
        n_msg = db.execute(
            "SELECT COUNT(*) FROM messages WHERE receiver_id=? AND seen=0", (my_id,)
        ).fetchone()[0]
    total = n_notif + n_msg

    with st.container(key="ctopbar_"):
        c1, c2, c3, c4 = st.columns([6, 1.2, 1.1, 1.1], vertical_alignment="center")
        with c1:
            md('<div class="brand">⚡ <b>SWER</b> <span>SOCIAL</span></div>')
        with c2:
            bell = "🔔" + (f" {total}" if total else "")
            if st.button(bell, key="top_bell", help="Bildirishnomalar"):
                go("Bildirishnomalar")
        with c3:
            if st.button("➕", key="top_new", help="Yangi post"):
                go("Yangi post")
        with c4:
            if st.button("⏻", key="top_out", help="Chiqish"):
                logout()

def render_sidenav(me):
    with st.container(key="csidenav_"):
        md('<div class="nav-title">MENYU</div>')
        for name, icon, slug in NAV:
            active = st.session_state.page == name
            if st.button(
                f"{icon}  {name}",
                key=f"nav_{slug}",
                width="stretch",
                type="primary" if active else "secondary",
            ):
                go(name)
        md('<div class="divider"></div>')
        md(
            f'<div class="me-chip"><span class="dot"></span>@{html.escape(me["username"])}</div>')
        if st.button("⏻ Chiqish", key="nav_logout", width="stretch"):
            logout()

def render_bottomnav(me):
    items = [
        ("🏠 Bosh", "Bosh sahifa"),
        ("🔍 Qidiruv", "Qidiruv"),
        ("➕", "Yangi post"),
        ("💬 Xabarlar", "Xabarlar"),
        ("👤 Profil", "Profil"),
    ]
    with st.container(key="cbottomnav_"):
        cols = st.columns(5)
        for col, (label, page) in zip(cols, items):
            with col:
                active = st.session_state.page == page
                if st.button(
                    label,
                    key=f"bn_{page}",
                    width="stretch",
                    type="primary" if active else "secondary",
                ):
                    go(page)

def render_stories(me):
    with conn() as db:
        rows = db.execute(
            f"{STORY_SELECT} WHERE stories.created >= datetime('now','-1 day') "
            "ORDER BY stories.id DESC LIMIT 40"
        ).fetchall()
    seen, stories = set(), []
    for s in rows:
        if s["user_id"] not in seen:
            seen.add(s["user_id"])
            stories.append(s)
    stories = stories[:6]

    with st.container(key="cstories_"):
        h1, h2 = st.columns([3, 1.5], vertical_alignment="center")
        with h1:
            md('<div class="sec-title">Hikoyalar</div>')
        with h2:
            if st.button("＋ Hikoya", key="add_story_btn", width="stretch"):
                add_story_dialog(me)
        if not stories:
            md(
                '<div class="muted tiny">Hozircha hikoyalar yo\'q. Birinchi hikoyani qo\'shing!</div>')
            return
        # Har doim 6 ta teng ustun: 1 ta hikoya bo'lsa ham chiroyli turadi
        cols = st.columns(6)
        for col, s in zip(cols[: len(stories)], stories):
            with col:
                with st.container(key=f"cstory_{s['id']}"):
                    av = media_path(s["avatar"]) if s["avatar"] else None
                    if av:
                        with st.container(key=f"cstoryav_{s['id']}"):
                            st.image(av, width=60)
                    else:
                        md(
                            f'<div class="story-ring">{avatar_html(s["username"], "story")}</div>')
                    if st.button("@" + s["username"], key=f"stbtn_{s['id']}"):
                        story_dialog(s["id"])

def render_post(post, me, prefix="feed"):
    my_id = me["id"]
    pid = post["id"]
    author = {"username": post["username"], "avatar": post["avatar"]}
    open_key = f"open_cm_{prefix}_{pid}"

    with st.container(key=f"cpost_{prefix}_{pid}"):
        # --- sarlavha: avatar, username, vaqt, menyu ---
        h1, h2, h3 = st.columns([1.3, 6.6, 1.1], vertical_alignment="center")
        with h1:
            render_avatar(author, key=f"{prefix}_{pid}")
        with h2:
            with st.container(key=f"cul_{prefix}_{pid}"):
                if st.button("@" + author["username"], key=f"ul_{prefix}_{pid}", help="Profilni ko'rish"):
                    go("Profil", profile_id=post["user_id"])
            md(f'<div class="muted tiny">{time_ago(post["created"])}</div>')
        with h3:
            if post["user_id"] == my_id:
                with st.popover("⋯"):
                    if st.button("🗑 O'chirish", key=f"del_{prefix}_{pid}", width="stretch"):
                        delete_post(pid, my_id)
                        st.rerun()

        # --- matn ---
        if post["text"]:
            body = html.escape(post["text"]).replace("\n", "<br>")
            md(f'<div class="post-text">{body}</div>')

        # --- rasm yoki video ---
        p = media_path(post["media"])
        if p:
            if post["media_type"] == "video":
                st.video(p)
            else:
                st.image(p, width="stretch")

        # --- statistika ---
        with conn() as db:
            liked = (
                db.execute(
                    "SELECT 1 FROM likes WHERE user_id=? AND post_id=?", (my_id, pid)
                ).fetchone()
                is not None
            )
            likes = db.execute("SELECT COUNT(*) FROM likes WHERE post_id=?", (pid,)).fetchone()[0]
            ncom = db.execute("SELECT COUNT(*) FROM comments WHERE post_id=?", (pid,)).fetchone()[0]

        # --- amallar: layk / izoh / ulashish ---
        with st.container(key=f"act_{prefix}_{pid}"):
            c1, c2, c3 = st.columns(3)
            with c1:
                if st.button(
                    ("❤️ " if liked else "🤍 ") + f"{likes} Layk",
                    key=f"lk_{prefix}_{pid}",
                    width="stretch",
                ):
                    toggle_like(pid, post["user_id"], my_id, me["username"])
                    st.rerun()
            with c2:
                if st.button(f"💬 {ncom} Izoh", key=f"cm_{prefix}_{pid}", width="stretch"):
                    st.session_state[open_key] = not st.session_state.get(open_key, False)
                    st.rerun()
            with c3:
                if st.button("↗ Ulashish", key=f"sh_{prefix}_{pid}", width="stretch"):
                    share_dialog(pid, author["username"])

        # --- izohlar (ochilganda) ---
        if st.session_state.get(open_key):
            with conn() as db:
                comments = db.execute(
                    """SELECT comments.text, users.username
                       FROM comments JOIN users ON users.id = comments.user_id
                       WHERE comments.post_id=? ORDER BY comments.id""",
                    (pid,),
                ).fetchall()
            if comments:
                items = "".join(
                    f'<div class="cmt"><b>@{html.escape(c["username"])}</b>'
                    f'{html.escape(c["text"] or "")}</div>'
                    for c in comments
                )
                md(f'<div class="cmt-list">{items}</div>')
            else:
                md(
                    '<div class="muted tiny cmt-empty">Hozircha izohlar yo\'q. Birinchi bo\'ling!</div>')
            ic, bc = st.columns([3.8, 1.8], vertical_alignment="center")
            with ic:
                ctext = st.text_input(
                    "Izoh",
                    key=f"ci_{prefix}_{pid}",
                    placeholder="Izoh yozing...",
                    label_visibility="collapsed",
                )
            with bc:
                if st.button("Yuborish", key=f"cs_{prefix}_{pid}", width="stretch"):
                    if ctext.strip():
                        add_comment(pid, ctext.strip(), post["user_id"], my_id, me["username"])
                        st.rerun()

def render_tile(post, prefix="grid"):
    pid = post["id"]
    with st.container(key=f"ctile_{prefix}_{pid}"):
        p = media_path(post["media"])
        if p and post["media_type"] == "video":
            md('<div class="tile-ph">▶<span>Video</span></div>')
        elif p:
            st.image(p, width="stretch")
        else:
            snippet = html.escape((post["text"] or "")[:90]) or "Post"
            md(f'<div class="tile-text">{snippet}</div>')
        if st.button("Ochish", key=f"tile_{prefix}_{pid}", width="stretch"):
            post_dialog(pid)

def render_person(person, me):
    my_id = me["id"]
    other_id = person["id"]
    with st.container(key=f"cperson_{other_id}"):
        c1, c2, c3 = st.columns([1, 3.2, 1.5], vertical_alignment="center")
        with c1:
            render_avatar(person, key=f"p_{other_id}")
        with c2:
            with st.container(key=f"cul_{other_id}"):
                if st.button("@" + person["username"], key=f"ulp_{other_id}"):
                    go("Profil", profile_id=other_id)
            bio = html.escape(person["bio"] or "")[:80]
            md(f'<div class="muted tiny">{bio or "Bio yo\'q"}</div>')
        with c3:
            if is_following(my_id, other_id):
                if st.button("Kuzatilmoqda", key=f"flw_{other_id}", width="stretch"):
                    with conn() as db:
                        db.execute(
                            "DELETE FROM follows WHERE follower_id=? AND following_id=?",
                            (my_id, other_id),
                        )
                    st.rerun()
            else:
                if st.button("＋ Kuzatish", key=f"flw_{other_id}", width="stretch", type="primary"):
                    with conn() as db:
                        db.execute(
                            "INSERT OR IGNORE INTO follows(follower_id, following_id) VALUES(?,?)",
                            (my_id, other_id),
                        )
                    notify(other_id, f"@{me['username']} sizga obuna bo'ldi.")
                    st.rerun()

def render_grid(posts, prefix):
    if not posts:
        md('<div class="empty">Hozircha postlar yo\'q.</div>')
        return
    for i in range(0, len(posts), 3):
        cols = st.columns(3, gap="small")
        for col, post in zip(cols, posts[i:i + 3]):
            with col:
                render_tile(post, prefix)

# DIALOGLAR (modal oynalar)
@st.dialog("Hikoya")
def story_dialog(story_id):
    with conn() as db:
        s = db.execute(
            """SELECT stories.*, users.username, users.avatar
               FROM stories JOIN users ON users.id = stories.user_id
               WHERE stories.id=?""",
            (story_id,),
        ).fetchone()
    if not s:
        st.warning("Hikoya topilmadi.")
        return
    md(
        f'<div><b>@{html.escape(s["username"])}</b> '
        f'<span class="muted tiny">· {time_ago(s["created"])}</span></div>')
    p = media_path(s["media"])
    if p:
        if s["media_type"] == "video":
            st.video(p)
        else:
            st.image(p, width="stretch")
    else:
        st.info("Fayl topilmadi.")
    if s["user_id"] == st.session_state.user_id:
        if st.button("🗑 Hikoyani o'chirish", key=f"delstory_{story_id}", width="stretch"):
            with conn() as db:
                db.execute("DELETE FROM stories WHERE id=?", (story_id,))
            st.rerun()

@st.dialog("Hikoya qo'shish")
def add_story_dialog(me):
    md('<div class="muted tiny">Hikoya 24 soat davomida ko\'rinadi.</div>')
    f = st.file_uploader("Rasm yoki video", type=[e[1:] for e in ALLOWED_EXT], key="story_file")
    if f and f.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        st.image(f, width="stretch")
    if st.button("Hikoya joylash", key="story_save", type="primary", width="stretch"):
        if not f:
            st.warning("Avval fayl tanlang.")
        else:
            path, kind = save_upload(f)
            if path:
                with conn() as db:
                    db.execute(
                        "INSERT INTO stories(user_id, media, media_type) VALUES(?,?,?)",
                        (me["id"], path, kind),
                    )
                st.rerun()

@st.dialog("Post")
def post_dialog(post_id):
    post = fetch_post(post_id)
    me = get_user(st.session_state.user_id)
    if not post or not me:
        st.warning("Post topilmadi.")
        return
    render_post(post, me, prefix="dlg")

@st.dialog("Ulashish")
def share_dialog(post_id, username):
    md(
        f'<div class="muted">@{html.escape(username)} posti havolasi:</div>')
    st.code(f"https://swer.social/p/{post_id}", language=None)
    md(
        '<div class="muted tiny">Havolani nusxalab do\'stlaringizga yuboring.</div>')

@st.dialog("Yangi post")
def compose_dialog(me):
    nonce = st.session_state.post_nonce
    text = st.text_area(
        "Matn", key=f"cd_text_{nonce}", placeholder="Nima haqida o'ylayapsiz?", height=120
    )
    up = st.file_uploader(
        "Rasm yoki video", type=[e[1:] for e in ALLOWED_EXT], key=f"cd_file_{nonce}"
    )
    if up and up.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        st.image(up, width="stretch")
    if st.button("Postni joylash", key=f"cd_btn_{nonce}", type="primary", width="stretch"):
        if not text.strip() and not up:
            st.warning("Matn yoki fayl kiriting.")
            return
        path, kind = "", ""
        if up:
            path, kind = save_upload(up)
            if not path:
                return
        with conn() as db:
            db.execute(
                "INSERT INTO posts(user_id, text, media, media_type) VALUES(?,?,?,?)",
                (me["id"], text.strip(), path, kind),
            )
        st.session_state.post_nonce = nonce + 1
        st.rerun()

@st.dialog("Profilni tahrirlash")
def edit_profile_dialog(profile):
    bio = st.text_area(
        "Bio", value=profile["bio"] or "", max_chars=200,
        placeholder="O'zingiz haqingizda qisqacha yozing...",
    )
    av = st.file_uploader(
        "Profil rasmi", type=["jpg", "jpeg", "png", "webp"], key="edit_avatar"
    )
    if av:
        st.image(av, width=110)
    if st.button("Saqlash", key="save_profile", type="primary", width="stretch"):
        avatar = profile["avatar"] or ""
        if av:
            path, _ = save_upload(av)
            if path:
                avatar = path
        with conn() as db:
            db.execute(
                "UPDATE users SET bio=?, avatar=? WHERE id=?",
                (bio.strip(), avatar, profile["id"]),
            )
        st.rerun()

# SAHIFALAR
def page_auth():
    with st.container(key="cauthwrap_"):
        md(
            """
            <div class="auth-hero">
              <div class="auth-logo">⚡</div>
              <h1>SWER <span>SOCIAL</span></h1>
              <p>Ulashing. Kuzating. Kashf eting.</p>
            </div>
            """)
        with st.container(key="cauth_"):
            tab_login, tab_reg = st.tabs(["Kirish", "Ro'yxatdan o'tish"])

            with tab_login:
                with st.form("login_form"):
                    username = st.text_input("Login", key="login_name", placeholder="Loginingiz")
                    password = st.text_input(
                        "Parol", type="password", key="login_pass", placeholder="Parolingiz"
                    )
                    submitted = st.form_submit_button("Kirish", type="primary", width="stretch")
                if submitted:
                    with conn() as db:
                        user = db.execute(
                            "SELECT * FROM users WHERE username=?", (username.strip(),)
                        ).fetchone()
                    if user and check_password(password, user["password"]):
                        st.session_state.user_id = user["id"]
                        st.session_state.profile_id = user["id"]
                        st.session_state.page = "Bosh sahifa"
                        st.rerun()
                    else:
                        st.error("Login yoki parol noto'g'ri.")

            with tab_reg:
                with st.form("register_form"):
                    new_name = st.text_input(
                        "Yangi login", key="register_name", placeholder="Kamida 3 belgi"
                    )
                    new_pass = st.text_input(
                        "Yangi parol", type="password", key="register_pass", placeholder="Kamida 6 belgi"
                    )
                    repeat_pass = st.text_input(
                        "Parolni takrorlang", type="password", key="register_repeat",
                        placeholder="Parolni yana kiriting",
                    )
                    submitted = st.form_submit_button(
                        "Ro'yxatdan o'tish", type="primary", width="stretch"
                    )
                if submitted:
                    if len(new_name.strip()) < 3 or len(new_pass) < 6:
                        st.warning("Login kamida 3, parol kamida 6 belgi bo'lsin.")
                    elif new_pass != repeat_pass:
                        st.error("Parollar mos emas.")
                    else:
                        try:
                            with conn() as db:
                                db.execute(
                                    "INSERT INTO users(username, password) VALUES(?,?)",
                                    (new_name.strip(), make_password(new_pass)),
                                )
                            st.success("Hisob yaratildi. Endi kiring!")
                        except sqlite3.IntegrityError:
                            st.error("Bu login band.")

def page_home(me):
    render_stories(me)

    with st.container(key="ccomposebar_"):
        if st.button("✍️  Nima haqida o'ylayapsiz? Yangi post yozing...", key="feed_compose", width="stretch"):
            compose_dialog(me)

    st.radio(
        "Lenta",
        ["Siz uchun", "Kuzatilganlar"],
        horizontal=True,
        label_visibility="collapsed",
        key="feed_mode",
    )

    if st.session_state.feed_mode == "Kuzatilganlar":
        posts = fetch_posts(
            "WHERE posts.user_id IN (SELECT following_id FROM follows WHERE follower_id=?) "
            "OR posts.user_id=?",
            (me["id"], me["id"]),
        )
    else:
        posts = fetch_posts()

    if not posts:
        md(
            '<div class="empty">Hozircha postlar yo\'q.<br>Birinchi postni siz joylang! 🚀</div>')
        return

    for post in posts:
        render_post(post, me, prefix="feed")

def page_newpost(me):
    md('<div class="page-title">➕ Yangi post</div>')
    nonce = st.session_state.post_nonce
    with st.container(key="ccompose_"):
        text = st.text_area(
            "Matn", key=f"np_text_{nonce}", placeholder="Nima haqida o'ylayapsiz?", height=140
        )
        up = st.file_uploader(
            "Rasm yoki video", type=[e[1:] for e in ALLOWED_EXT], key=f"np_file_{nonce}"
        )
        if up and up.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            st.image(up, width="stretch")
        if st.button("Postni joylash", key=f"np_btn_{nonce}", type="primary", width="stretch"):
            if not text.strip() and not up:
                st.warning("Matn yoki fayl kiriting.")
                return
            path, kind = "", ""
            if up:
                path, kind = save_upload(up)
                if not path:
                    return
            with conn() as db:
                db.execute(
                    "INSERT INTO posts(user_id, text, media, media_type) VALUES(?,?,?,?)",
                    (me["id"], text.strip(), path, kind),
                )
            st.session_state.post_nonce = nonce + 1
            st.toast("Post joylandi! 🎉")
            go("Bosh sahifa")

def page_profile(me):
    my_id = me["id"]
    pid = st.session_state.profile_id or my_id
    profile = get_user(pid)
    if not profile:
        st.error("Profil topilmadi.")
        return

    with conn() as db:
        post_total = db.execute("SELECT COUNT(*) FROM posts WHERE user_id=?", (pid,)).fetchone()[0]
    bio_txt = html.escape(profile["bio"] or "").replace("\n", "<br>") or "Hozircha bio yo'q."

    with st.container(key="cprofile_"):
        a, b = st.columns([1, 2.5], vertical_alignment="center")
        with a:
            render_avatar(profile, key="profile", big=True)
        with b:
            md(
                f"""
                <div class="pf-name">@{html.escape(profile["username"])}</div>
                <div class="stats">
                  <div><b>{post_total}</b><span>Postlar</span></div>
                  <div><b>{followers_count(pid)}</b><span>Kuzatuvchilar</span></div>
                  <div><b>{following_count(pid)}</b><span>Kuzatilganlar</span></div>
                </div>
                <div class="pf-bio">{bio_txt}</div>
                """)
        if pid == my_id:
            c1, c2 = st.columns(2)
            with c1:
                if st.button("✏️ Profilni tahrirlash", key="edit_profile", width="stretch"):
                    edit_profile_dialog(profile)
            with c2:
                if st.button("➕ Yangi post", key="profile_new", width="stretch"):
                    go("Yangi post")
        else:
            c1, c2 = st.columns(2)
            with c1:
                if is_following(my_id, pid):
                    if st.button("Kuzatilmoqda ✓", key="follow_btn", width="stretch"):
                        with conn() as db:
                            db.execute(
                                "DELETE FROM follows WHERE follower_id=? AND following_id=?",
                                (my_id, pid),
                            )
                        st.rerun()
                else:
                    if st.button("＋ Kuzatish", key="follow_btn", width="stretch", type="primary"):
                        with conn() as db:
                            db.execute(
                                "INSERT OR IGNORE INTO follows(follower_id, following_id) VALUES(?,?)",
                                (my_id, pid),
                            )
                        notify(pid, f"@{me['username']} sizga obuna bo'ldi.")
                        st.rerun()
            with c2:
                if st.button("✉️ Xabar", key="profile_msg", width="stretch"):
                    go("Xabarlar", chat_with=pid)

    md('<div class="page-title small">Postlar</div>')
    with conn() as db:
        user_posts = db.execute(
            "SELECT * FROM posts WHERE user_id=? ORDER BY id DESC", (pid,)
        ).fetchall()
    render_grid(user_posts, "profile")

def page_search(me):
    my_id = me["id"]
    md('<div class="page-title">🔍 Qidiruv</div>')
    q = (st.text_input(
        "Qidiruv",
        placeholder="Odamlarni va postlarni qidirish...",
        label_visibility="collapsed",
        key="search_q",
    ) or "").strip()

    if q:
        with conn() as db:
            people = db.execute(
                "SELECT * FROM users WHERE username LIKE ? AND id != ? ORDER BY username LIMIT 30",
                ("%" + q + "%", my_id),
            ).fetchall()
        found = fetch_posts("WHERE posts.text LIKE ?", ("%" + q + "%",), limit=18)

        md('<div class="page-title small">Odamlar</div>')
        if people:
            for person in people:
                render_person(person, me)
        else:
            md('<div class="muted tiny">Odam topilmadi.</div>')

        md('<div class="page-title small">Postlar</div>')
        render_grid(found, "search")
        return

    # Qidiruv bo'sh bo'lsa: taklif etilganlar + ommabop postlar
    with conn() as db:
        people = db.execute(
            """SELECT users.*, (SELECT COUNT(*) FROM follows f WHERE f.following_id = users.id) AS flw
               FROM users WHERE users.id != ? ORDER BY flw DESC, users.username LIMIT 5""",
            (my_id,),
        ).fetchall()
    popular = fetch_posts(
        order="(SELECT COUNT(*) FROM likes l WHERE l.post_id = posts.id) DESC, posts.id DESC",
        limit=9,
    )

    if people:
        md('<div class="page-title small">Taklif etilganlar</div>')
        for person in people:
            render_person(person, me)

    md('<div class="page-title small">Ommabop postlar</div>')
    render_grid(popular, "explore")

def page_messages(me):
    my_id = me["id"]
    chat_with = st.session_state.chat_with

    # ---------------- chat ko'rinishi ----------------
    if chat_with:
        other = get_user(chat_with)
        if not other:
            st.session_state.chat_with = None
            st.rerun()
        h1, h2 = st.columns([1, 5], vertical_alignment="center")
        with h1:
            if st.button("←", key="chat_back", width="stretch", help="Orqaga"):
                st.session_state.chat_with = None
                st.rerun()
        with h2:
            md(
                f'<div class="chat-title">@{html.escape(other["username"])}</div>')

        with conn() as db:
            msgs = db.execute(
                """SELECT * FROM messages
                   WHERE (sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?)
                   ORDER BY id""",
                (my_id, chat_with, chat_with, my_id),
            ).fetchall()
            # Kirgan xabarlarni o'qilgan deb belgilash
            db.execute(
                "UPDATE messages SET seen=1 WHERE sender_id=? AND receiver_id=? AND seen=0",
                (chat_with, my_id),
            )

        if msgs:
            rows = []
            for m in msgs:
                body = html.escape(m["text"] or "").replace("\n", "<br>")
                if m["sender_id"] == my_id:
                    rows.append(f'<div class="msg me"><div class="bubble me">{body}</div></div>')
                else:
                    rows.append(f'<div class="msg"><div class="bubble">{body}</div></div>')
            md(f'<div class="chatbox">{"".join(rows)}</div>')
        else:
            md(
                '<div class="empty">Hali xabarlar yo\'q. Birinchi xabarni yozing! 👋</div>')

        with st.form(key=f"chat_form_{chat_with}", clear_on_submit=True):
            fc1, fc2 = st.columns([3.8, 1.8], vertical_alignment="center")
            with fc1:
                txt = st.text_input(
                    "Xabar", placeholder="Xabar yozing...", label_visibility="collapsed"
                )
            with fc2:
                sent = st.form_submit_button("Yuborish", type="primary", width="stretch")
            if sent and txt.strip():
                with conn() as db:
                    db.execute(
                        "INSERT INTO messages(sender_id, receiver_id, text) VALUES(?,?,?)",
                        (my_id, chat_with, txt.strip()),
                    )
                notify(chat_with, f"@{me['username']} sizga xabar yubordi.")
                st.rerun()
        return

    # ---------------- suhbatlar ro'yxati ----------------
    md('<div class="page-title">💬 Xabarlar</div>')
    with conn() as db:
        users = db.execute(
            "SELECT id, username, avatar FROM users WHERE id != ? ORDER BY username", (my_id,)
        ).fetchall()
        last_map, last_id, unread_map = {}, {}, {}
        for m in db.execute(
            "SELECT * FROM messages WHERE sender_id=? OR receiver_id=? ORDER BY id", (my_id, my_id)
        ).fetchall():
            other_id = m["receiver_id"] if m["sender_id"] == my_id else m["sender_id"]
            last_map[other_id] = m["text"] or ""
            last_id[other_id] = m["id"]
            if m["receiver_id"] == my_id and not m["seen"]:
                unread_map[other_id] = unread_map.get(other_id, 0) + 1

    if not users:
        md(
            '<div class="empty">Hozircha boshqa foydalanuvchilar yo\'q.</div>')
        return

    # Oxirgi xabari borlar yuqorida turadi
    ordered = sorted(users, key=lambda u: last_id.get(u["id"], -1), reverse=True)
    for u in ordered:
        unread = unread_map.get(u["id"], 0)
        last = last_map.get(u["id"])
        last_txt = html.escape(last[:70]) if last else "Hali xabar yo'q"
        with st.container(key=f"cchat_{u['id']}"):
            with st.container(key=f"culc_{u['id']}"):
                label = "@" + u["username"] + (f"  🔵 {unread}" if unread else "")
                if st.button(label, key=f"opn_{u['id']}"):
                    st.session_state.chat_with = u["id"]
                    st.rerun()
            md(f'<div class="muted tiny">{last_txt}</div>')

def page_notifications(me):
    my_id = me["id"]
    with conn() as db:
        notices = db.execute(
            "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100", (my_id,)
        ).fetchall()

    md('<div class="page-title">🔔 Bildirishnomalar</div>')
    if not notices:
        md(
            '<div class="empty">Bildirishnomalar yo\'q.</div>')
        return

    unseen = sum(1 for n in notices if not n["seen"])
    if unseen:
        if st.button(
            f"✓ Barchasini o'qilgan deb belgilash ({unseen})", key="seen_all", width="stretch"
        ):
            with conn() as db:
                db.execute("UPDATE notifications SET seen=1 WHERE user_id=?", (my_id,))
            st.rerun()

    items = []
    for n in notices:
        cls = "notif unread" if not n["seen"] else "notif"
        items.append(
            f'<div class="{cls}">'
            f'<div class="notif-ic">{notif_icon(n["message"])}</div>'
            f'<div><div class="notif-txt">{html.escape(n["message"] or "")}</div>'
            f'<div class="muted tiny">{time_ago(n["created"])}</div></div></div>'
        )
    md("".join(items))

# ASOSIY OQIM
ROUTES = {
    "Bosh sahifa": page_home,
    "Qidiruv": page_search,
    "Yangi post": page_newpost,
    "Xabarlar": page_messages,
    "Bildirishnomalar": page_notifications,
    "Profil": page_profile,
}

def main():
    init_db()
    inject_css()
    for k, v in DEFAULTS.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Kirish tekshiruvi
    if st.session_state.user_id is None:
        page_auth()
        return

    me = get_user(st.session_state.user_id)
    if not me:
        st.session_state.user_id = None
        st.rerun()

    if st.session_state.profile_id is None:
        st.session_state.profile_id = me["id"]

    render_topbar(me)

    # Desktop: chap menyu + kontent. Mobil: menyu pastda (CSS orqali).
    nav_col, main_col = st.columns([1, 3.1], gap="large")
    with nav_col:
        render_sidenav(me)
    with main_col:
        page = st.session_state.page if st.session_state.page in ROUTES else "Bosh sahifa"
        ROUTES[page](me)

    render_bottomnav(me)

if __name__ == "__main__":
    main()
