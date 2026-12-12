
import streamlit as st
import sqlite3
import hashlib
import secrets
import os
import uuid
from datetime import datetime, timedelta

st.set_page_config(
    page_title="SWER SOCIAL 3.0",
    page_icon="⚡",
    layout="wide"
)

DB = "swer_social.db"
MEDIA_DIR = "uploads"
os.makedirs(MEDIA_DIR, exist_ok=True)

# ================= DATABASE =================

def conn():
    db = sqlite3.connect(DB, timeout=20)
    db.execute("PRAGMA foreign_keys=ON")
    return db

def init_db():
    with conn() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            salt TEXT NOT NULL,
            bio TEXT DEFAULT '',
            avatar TEXT DEFAULT '',
            joined TEXT
        );

        CREATE TABLE IF NOT EXISTS posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            content TEXT,
            media TEXT DEFAULT '',
            media_type TEXT DEFAULT '',
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS likes(
            post_id INTEGER,
            username TEXT,
            UNIQUE(post_id, username)
        );

        CREATE TABLE IF NOT EXISTS comments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER,
            username TEXT,
            content TEXT,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS follows(
            follower TEXT,
            following TEXT,
            UNIQUE(follower, following)
        );

        CREATE TABLE IF NOT EXISTS stories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            content TEXT,
            media TEXT DEFAULT '',
            media_type TEXT DEFAULT '',
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT,
            receiver TEXT,
            content TEXT,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receiver TEXT,
            sender TEXT,
            message TEXT,
            created TEXT,
            seen INTEGER DEFAULT 0
        );
        """)

        # Eski bazaga yangi ustunlarni qo'shish
        for table, column, definition in [
            ("users", "avatar", "TEXT DEFAULT ''"),
            ("posts", "media", "TEXT DEFAULT ''"),
            ("posts", "media_type", "TEXT DEFAULT ''"),
            ("stories", "media", "TEXT DEFAULT ''"),
            ("stories", "media_type", "TEXT DEFAULT ''")
        ]:
            columns = [
                row[1] for row in
                db.execute(f"PRAGMA table_info({table})").fetchall()
            ]
            if column not in columns:
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                )

init_db()

# ================= HELPERS =================

def now():
    return datetime.now().isoformat(timespec="seconds")

def save_upload(uploaded):
    if uploaded is None:
        return "", ""

    extension = os.path.splitext(uploaded.name)[1].lower()
    allowed = [
        ".jpg", ".jpeg", ".png", ".webp",
        ".mp4", ".mov", ".webm"
    ]

    if extension not in allowed:
        raise ValueError("Bu fayl turi qo‘llab-quvvatlanmaydi.")

    if uploaded.size > 50 * 1024 * 1024:
        raise ValueError("Fayl hajmi 50 MB dan oshmasin.")

    filename = str(uuid.uuid4()) + extension
    path = os.path.join(MEDIA_DIR, filename)

    with open(path, "wb") as f:
        f.write(uploaded.getbuffer())

    kind = "video" if extension in [".mp4", ".mov", ".webm"] else "image"
    return path, kind

def show_media(path, kind):
    if not path or not os.path.exists(path):
        return

    if kind == "video":
        st.video(path)
    else:
        st.image(path, use_container_width=True)

def notify(receiver, sender, message):
    if receiver == sender:
        return
    with conn() as db:
        db.execute("""
        INSERT INTO notifications(receiver,sender,message,created)
        VALUES(?,?,?,?)
        """, (receiver, sender, message, now()))

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(),
        bytes.fromhex(salt), 200000
    ).hex()

def register(username, password):
    username = username.strip()

    if len(username) < 3:
        return False, "Username kamida 3 ta belgidan iborat bo‘lsin."

    if not username.replace("_", "").isalnum():
        return False, "Faqat harf, raqam va _ ishlating."

    if len(password) < 6:
        return False, "Parol kamida 6 ta belgidan iborat bo‘lsin."

    salt = secrets.token_hex(16)

    try:
        with conn() as db:
            db.execute("""
            INSERT INTO users(username,password,salt,joined)
            VALUES(?,?,?,?)
            """, (
                username,
                hash_password(password, salt),
                salt,
                now()
            ))
        return True, "Akkaunt yaratildi!"
    except sqlite3.IntegrityError:
        return False, "Bu username band."

def login(username, password):
    with conn() as db:
        row = db.execute("""
        SELECT password,salt FROM users WHERE username=?
        """, (username.strip(),)).fetchone()

    if not row:
        return False

    return secrets.compare_digest(
        hash_password(password, row[1]), row[0]
    )

def get_users():
    with conn() as db:
        return [
            r[0] for r in db.execute(
                "SELECT username FROM users ORDER BY username"
            ).fetchall()
        ]

def profile(username):
    with conn() as db:
        return db.execute("""
        SELECT username,bio,avatar,joined
        FROM users WHERE username=?
        """, (username,)).fetchone()

def counts(username):
    with conn() as db:
        posts = db.execute(
            "SELECT COUNT(*) FROM posts WHERE username=?",
            (username,)
        ).fetchone()[0]

        followers = db.execute(
            "SELECT COUNT(*) FROM follows WHERE following=?",
            (username,)
        ).fetchone()[0]

        following = db.execute(
            "SELECT COUNT(*) FROM follows WHERE follower=?",
            (username,)
        ).fetchone()[0]

    return posts, followers, following

# ================= POSTS =================

def add_post(username, content, media="", media_type=""):
    with conn() as db:
        db.execute("""
        INSERT INTO posts(username,content,media,media_type,created)
        VALUES(?,?,?,?,?)
        """, (username, content, media, media_type, now()))

def get_posts(search=""):
    with conn() as db:
        return db.execute("""
        SELECT p.id,p.username,p.content,p.media,p.media_type,p.created,
        (SELECT COUNT(*) FROM likes WHERE post_id=p.id)
        FROM posts p
        WHERE p.content LIKE ? OR p.username LIKE ?
        ORDER BY p.id DESC
        """, (f"%{search}%", f"%{search}%")).fetchall()

def delete_post(pid, username):
    with conn() as db:
        row = db.execute(
            "SELECT media FROM posts WHERE id=? AND username=?",
            (pid, username)
        ).fetchone()

        if not row:
            return

        path = row[0]
        db.execute("DELETE FROM likes WHERE post_id=?", (pid,))
        db.execute("DELETE FROM comments WHERE post_id=?", (pid,))
        db.execute("DELETE FROM posts WHERE id=?", (pid,))

        if path and os.path.exists(path):
            os.remove(path)

def liked(pid, username):
    with conn() as db:
        return db.execute("""
        SELECT 1 FROM likes WHERE post_id=? AND username=?
        """, (pid, username)).fetchone() is not None

def toggle_like(pid, username):
    with conn() as db:
        exists = db.execute("""
        SELECT 1 FROM likes WHERE post_id=? AND username=?
        """, (pid, username)).fetchone()

        if exists:
            db.execute(
                "DELETE FROM likes WHERE post_id=? AND username=?",
                (pid, username)
            )
        else:
            db.execute(
                "INSERT OR IGNORE INTO likes VALUES(?,?)",
                (pid, username)
            )
            author = db.execute(
                "SELECT username FROM posts WHERE id=?", (pid,)
            ).fetchone()

            if author:
                notify(author[0], username, "❤️ Postingizga like bosdi")

def add_comment(pid, username, content):
    with conn() as db:
        author = db.execute(
            "SELECT username FROM posts WHERE id=?", (pid,)
        ).fetchone()

        db.execute("""
        INSERT INTO comments(post_id,username,content,created)
        VALUES(?,?,?,?)
        """, (pid, username, content, now()))

    if author:
        notify(author[0], username, "💬 Postingizga izoh yozdi")

def get_comments(pid):
    with conn() as db:
        return db.execute("""
        SELECT username,content,created
        FROM comments WHERE post_id=?
        ORDER BY id DESC
        """, (pid,)).fetchall()

# ================= FOLLOW =================

def following(username, target):
    with conn() as db:
        return db.execute("""
        SELECT 1 FROM follows
        WHERE follower=? AND following=?
        """, (username, target)).fetchone() is not None

def follow(username, target):
    if username == target:
        return

    with conn() as db:
        if following(username, target):
            db.execute("""
            DELETE FROM follows
            WHERE follower=? AND following=?
            """, (username, target))
        else:
            db.execute("""
            INSERT OR IGNORE INTO follows VALUES(?,?)
            """, (username, target))
            notify(target, username, "➕ Sizga obuna bo‘ldi")

# ================= STORIES =================

def add_story(username, content, media="", media_type=""):
    with conn() as db:
        db.execute("""
        INSERT INTO stories(username,content,media,media_type,created)
        VALUES(?,?,?,?,?)
        """, (username, content, media, media_type, now()))

def get_stories():
    cutoff = (
        datetime.now() - timedelta(hours=24)
    ).isoformat()

    with conn() as db:
        return db.execute("""
        SELECT username,content,media,media_type,created
        FROM stories WHERE created>?
        ORDER BY id DESC
        """, (cutoff,)).fetchall()

# ================= CHAT =================

def send_message(sender, receiver, content):
    with conn() as db:
        db.execute("""
        INSERT INTO messages(sender,receiver,content,created)
        VALUES(?,?,?,?)
        """, (sender, receiver, content, now()))

    notify(receiver, sender, "💬 Sizga yangi xabar yubordi")

def get_messages(a, b):
    with conn() as db:
        return db.execute("""
        SELECT sender,content,created
        FROM messages
        WHERE (sender=? AND receiver=?)
        OR (sender=? AND receiver=?)
        ORDER BY id ASC
        """, (a, b, b, a)).fetchall()

# ================= NOTIFICATIONS =================

def get_notifications(username):
    with conn() as db:
        return db.execute("""
        SELECT id,sender,message,created,seen
        FROM notifications WHERE receiver=?
        ORDER BY id DESC
        """, (username,)).fetchall()

# ================= DESIGN =================

st.markdown("""
<style>
.stApp {
    background: #08090c;
    color: #f5f5f5;
}
section[data-testid="stSidebar"] {
    background: #111318;
    border-right: 1px solid #333;
}
.brand {
    font-size: 35px;
    font-weight: 900;
    letter-spacing: 2px;
}
div[data-testid="stMetric"] {
    background: #171a21;
    padding: 15px;
    border-radius: 12px;
    border: 1px solid #333;
}
.stButton button {
    border-radius: 10px;
    background: #222630;
    color: white;
    border: 1px solid #555;
}
.stButton button:hover {
    border-color: white;
}
</style>
""", unsafe_allow_html=True)

# ================= AUTH =================

if "user" not in st.session_state:
    st.session_state.user = ""

if not st.session_state.user:
    st.markdown(
        '<div class="brand">⚡ SWER SOCIAL</div>',
        unsafe_allow_html=True
    )
    st.caption("CONNECT • SHARE • DISCOVER")

    tab1, tab2 = st.tabs(["🔐 Kirish", "➕ Ro‘yxatdan o‘tish"])

    with tab1:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Parol", type="password")
            submit = st.form_submit_button("Kirish")

            if submit:
                if login(username, password):
                    st.session_state.user = username.strip()
                    st.rerun()
                else:
                    st.error("Username yoki parol noto‘g‘ri.")

    with tab2:
        with st.form("register_form"):
            new_user = st.text_input("Yangi username")
            new_pass = st.text_input("Yangi parol", type="password")
            confirm = st.text_input("Parolni takrorlang", type="password")
            submit = st.form_submit_button("Akkaunt yaratish")

            if submit:
                if new_pass != confirm:
                    st.error("Parollar mos emas.")
                else:
                    ok, message = register(new_user, new_pass)
                    if ok:
                        st.success(message)
                    else:
                        st.error(message)

    st.stop()

# ================= MAIN =================

me = st.session_state.user

with st.sidebar:
    st.markdown("## ⚡ SWER SOCIAL")
    st.write("👤 " + me)

    page = st.radio("MENYU", [
        "🏠 Bosh sahifa",
        "⭕ Stories",
        "🌍 Explore",
        "👤 Profil",
        "💬 Chat",
        "🔔 Bildirishnomalar"
    ])

    if st.button("🚪 Chiqish", use_container_width=True):
        st.session_state.user = ""
        st.rerun()

# ================= HOME =================

if page == "🏠 Bosh sahifa":
    st.markdown(
        '<div class="brand">⚡ SWER SOCIAL</div>',
        unsafe_allow_html=True
    )
    st.caption("Your social world")

    st.subheader("📝 Yangi post")

    with st.form("post_form", clear_on_submit=True):
        content = st.text_area(
            "Nima haqida yozmoqchisiz?",
            max_chars=2000
        )
        media = st.file_uploader(
            "Rasm yoki video",
            type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"]
        )
        submit = st.form_submit_button("🚀 Joylash")

        if submit:
            if content.strip() or media:
                try:
                    path, kind = save_upload(media)
                    add_post(me, content.strip(), path, kind)
                    st.success("Post joylandi!")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
            else:
                st.warning("Matn yoki media tanlang.")

    st.divider()
    search = st.text_input("🔎 Postlarni qidirish")

    for p in get_posts(search):
        pid, author, text, path, kind, created, likes = p

        with st.container(border=True):
            info = profile(author)
            if info and info[2] and os.path.exists(info[2]):
                st.image(info[2], width=55)

            st.markdown(f"**👤 {author}**")
            st.caption(created)

            if text:
                st.write(text)

            show_media(path, kind)
            st.caption(f"❤️ {likes}")

            a, b = st.columns(2)

            with a:
                label = "💔 Unlike" if liked(pid, me) else "❤️ Like"
                if st.button(label, key=f"like{pid}"):
                    toggle_like(pid, me)
                    st.rerun()

            with b:
                if author == me and st.button("🗑 O‘chirish", key=f"delete{pid}"):
                    delete_post(pid, me)
                    st.rerun()

            with st.expander(f"💬 Izohlar ({len(get_comments(pid))})"):
                for cm in get_comments(pid):
                    st.write(f"**{cm[0]}:** {cm[1]}")
                    st.caption(cm[2])

                with st.form(f"comment{pid}", clear_on_submit=True):
                    comment = st.text_input("Izoh yozing")
                    send = st.form_submit_button("Yuborish")

                    if send and comment.strip():
                        add_comment(pid, me, comment.strip())
                        st.rerun()

# ================= STORIES =================

elif page == "⭕ Stories":
    st.title("⭕ SWER STORIES")
    st.caption("Stories 24 soatdan keyin muddati tugaydi.")

    with st.form("story_form", clear_on_submit=True):
        text = st.text_area("Hikoya yozing", max_chars=500)
        media = st.file_uploader(
            "Story uchun rasm yoki video",
            type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"]
        )
        send = st.form_submit_button("➕ Story joylash")

        if send:
            if text.strip() or media:
                try:
                    path, kind = save_upload(media)
                    add_story(me, text.strip(), path, kind)
                    st.success("Story joylandi!")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    st.divider()

    for s in get_stories():
        author, text, path, kind, created = s
        with st.container(border=True):
            st.markdown(f"**⭕ {author}**")
            if text:
                st.write(text)
            show_media(path, kind)
            st.caption(created)

# ================= EXPLORE =================

elif page == "🌍 Explore":
    st.title("🌍 SWER EXPLORE")
    search = st.text_input("🔎 Username qidirish")

    for username in get_users():
        if username == me or search.lower() not in username.lower():
            continue

        with st.container(border=True):
            info = profile(username)

            if info and info[2] and os.path.exists(info[2]):
                st.image(info[2], width=75)

            st.subheader("👤 " + username)
            st.write(info[1] or "Bio hali yozilmagan.")

            a, b = st.columns(2)

            with a:
                label = (
                    "➖ Obunani bekor qilish"
                    if following(me, username)
                    else "➕ Obuna bo‘lish"
                )
                if st.button(label, key=f"follow{username}"):
                    follow(me, username)
                    st.rerun()

            with b:
                if st.button("💬 Xabar", key=f"message{username}"):
                    st.session_state.chat_target = username
                    st.session_state.page_chat = True
                    st.rerun()

# ================= PROFILE =================

elif page == "👤 Profil":
    info = profile(me)
    posts_count, followers, following_count = counts(me)

    st.title("👤 " + me)

    if info and info[2] and os.path.exists(info[2]):
        st.image(info[2], width=130)

    st.write(info[1] or "Bio mavjud emas.")

    a, b, c = st.columns(3)
    a.metric("Postlar", posts_count)
    b.metric("Obunachilar", followers)
    c.metric("Obunalar", following_count)

    st.subheader("⚙️ Profilni tahrirlash")

    with st.form("edit_profile"):
        bio_text = st.text_area("Bio", value=info[1] or "")
        avatar = st.file_uploader(
            "Profil rasmi",
            type=["jpg", "jpeg", "png", "webp"]
        )
        save = st.form_submit_button("💾 Saqlash")

        if save:
            try:
                avatar_path = info[2] or ""
                if avatar:
                    avatar_path, _ = save_upload(avatar)

                with conn() as db:
                    db.execute("""
                    UPDATE users SET bio=?,avatar=?
                    WHERE username=?
                    """, (bio_text, avatar_path, me))
if st.button("Profilni saqlash"):
    try:
        with sqlite3.connect(DB) as db:
            db.execute(
                "UPDATE users SET bio = ? WHERE id = ?",
                (new_bio, st.session_state.user_id)
            )

        st.success("Profil yangilandi!")
        st.rerun()

    except Exception as e:
        st.error(f"Xatolik: {e}")      

