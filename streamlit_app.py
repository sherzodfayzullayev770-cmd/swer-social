
import streamlit as st
import sqlite3
import hashlib
import secrets
import os
from datetime import datetime
from contextlib import contextmanager

st.set_page_config(page_title="SWER SOCIAL", page_icon="⚡", layout="wide")

DB = "swer_social_30.db"
UPLOAD_DIR = "swer_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# DATABASE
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

def init_db():
    with conn() as db:
        db.executescript("""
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
        """)

init_db()

# HELPERS
def make_password(password):
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), 150000
    ).hex()
    return salt + "$" + hashed

def check_password(password, saved):
    try:
        salt, old_hash = saved.split("$")
        new_hash = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), 150000
        ).hex()
        return secrets.compare_digest(new_hash, old_hash)
    except Exception:
        return False

def get_user(user_id):
    with conn() as db:
        return db.execute(
            "SELECT * FROM users WHERE id=?", (user_id,)
        ).fetchone()

def notify(user_id, message):
    with conn() as db:
        db.execute(
            "INSERT INTO notifications(user_id,message) VALUES(?,?)",
            (user_id, message)
        )

def save_upload(file):
    if not file:
        return "", ""
    ext = os.path.splitext(file.name)[1].lower()
    allowed = [".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm"]
    if ext not in allowed or file.size > 50 * 1024 * 1024:
        st.error("Fayl turi noto‘g‘ri yoki hajmi 50 MB dan katta.")
        return "", ""
    name = secrets.token_hex(12) + ext
    path = os.path.join(UPLOAD_DIR, name)
    with open(path, "wb") as f:
        f.write(file.getbuffer())
    return path, "video" if ext in [".mp4", ".mov", ".webm"] else "image"

def show_media(path, kind):
    if path and os.path.exists(path):
        if kind == "video":
            st.video(path)
        else:
            st.image(path, use_container_width=True)

def follow_count(user_id, column):
    if column not in ("follower_id", "following_id"):
        return 0
    with conn() as db:
        return db.execute(
            f"SELECT COUNT(*) FROM follows WHERE {column}=?",
            (user_id,)
        ).fetchone()[0]

# SESSION
for key, value in {
    "user_id": None,
    "page": "Bosh sahifa",
    "profile_id": None
}.items():
    if key not in st.session_state:
        st.session_state[key] = value

# DESIGN
st.markdown("""
<style>
.stApp {background:#090909;color:#eeeeee;}
section[data-testid="stSidebar"] {background:#111111;}
div[data-testid="stButton"] button {
    border-radius:10px;
    border:1px solid #555;
    background:#191919;
    color:white;
}
div[data-testid="stButton"] button:hover {
    border-color:#aaa;
    color:white;
}
h1,h2,h3 {color:#ffffff;}
</style>
""", unsafe_allow_html=True)

st.title("⚡ SWER SOCIAL")
st.caption("Connect. Share. Discover.")

# LOGIN / REGISTER
if st.session_state.user_id is None:
    login_tab, register_tab = st.tabs(["Kirish", "Ro‘yxatdan o‘tish"])

    with login_tab:
        username = st.text_input("Login", key="login_name")
        password = st.text_input("Parol", type="password", key="login_pass")

        if st.button("Kirish", use_container_width=True):
            with conn() as db:
                user = db.execute(
                    "SELECT * FROM users WHERE username=?",
                    (username.strip(),)
                ).fetchone()

            if user and check_password(password, user["password"]):
                st.session_state.user_id = user["id"]
                st.session_state.profile_id = user["id"]
                st.rerun()
            else:
                st.error("Login yoki parol noto‘g‘ri.")

    with register_tab:
        new_name = st.text_input("Yangi login", key="register_name")
        new_pass = st.text_input("Yangi parol", type="password", key="register_pass")
        repeat_pass = st.text_input("Parolni takrorlang", type="password")

        if st.button("Hisob yaratish", use_container_width=True):
            if len(new_name.strip()) < 3 or len(new_pass) < 6:
                st.warning("Login kamida 3, parol kamida 6 belgi bo‘lsin.")
            elif new_pass != repeat_pass:
                st.error("Parollar mos emas.")
            else:
                try:
                    with conn() as db:
                        db.execute(
                            "INSERT INTO users(username,password) VALUES(?,?)",
                            (new_name.strip(), make_password(new_pass))
                        )
                    st.success("Hisob yaratildi. Endi kiring!")
                except sqlite3.IntegrityError:
                    st.error("Bu login band.")

    st.stop()

me = get_user(st.session_state.user_id)
if not me:
    st.session_state.user_id = None
    st.rerun()

my_id = me["id"]
my_name = me["username"]

# NAVIGATION
pages = [
    "Bosh sahifa", "Post yaratish", "Profilim",
    "Qidiruv", "Hikoyalar", "Xabarlar", "Bildirishnomalar"
]

with st.sidebar:
    st.markdown("## ⚡ SWER SOCIAL")
    page = st.radio("Menyu", pages, key="page")
    st.divider()
    st.write("👤 @" + my_name)
    if st.button("Chiqish", use_container_width=True):
        st.session_state.user_id = None
        st.rerun()

# CREATE POST
if page == "Post yaratish":
    st.subheader("➕ Yangi post")
    post_text = st.text_area("Matn")
    post_file = st.file_uploader(
        "Rasm yoki video",
        type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"]
    )

    if st.button("Postni joylash"):
        if not post_text.strip() and not post_file:
            st.warning("Matn yoki fayl kiriting.")
        else:
            path, kind = save_upload(post_file)
            with conn() as db:
                db.execute(
                    "INSERT INTO posts(user_id,text,media,media_type) VALUES(?,?,?,?)",
                    (my_id, post_text.strip(), path, kind)
                )
            st.success("Post joylandi!")
            st.rerun()

# HOME FEED
elif page == "Bosh sahifa":
    st.subheader("🏠 Yangiliklar")

    with conn() as db:
        posts = db.execute("""
            SELECT posts.*, users.username, users.avatar
            FROM posts JOIN users ON users.id=posts.user_id
            ORDER BY posts.id DESC LIMIT 50
        """).fetchall()

    if not posts:
        st.info("Hozircha postlar yo‘q. Birinchi postni joylang!")

    for post in posts:
        with st.container(border=True):
            st.markdown("**@" + post["username"] + "**")
            if post["avatar"] and os.path.exists(post["avatar"]):
                st.image(post["avatar"], width=55)
            st.write(post["text"])
            show_media(post["media"], post["media_type"])
            st.caption(post["created"])

            with conn() as db:
                liked = db.execute(
                    "SELECT 1 FROM likes WHERE user_id=? AND post_id=?",
                    (my_id, post["id"])
                ).fetchone()
                likes = db.execute(
                    "SELECT COUNT(*) FROM likes WHERE post_id=?",
                    (post["id"],)
                ).fetchone()[0]

            if liked:
                if st.button(f"❤️ {likes}", key=f"unlike{post['id']}"):
                    with conn() as db:
                        db.execute(
                            "DELETE FROM likes WHERE user_id=? AND post_id=?",
                            (my_id, post["id"])
                        )
                    st.rerun()
            else:
                if st.button(f"🤍 {likes}", key=f"like{post['id']}"):
                    with conn() as db:
                        db.execute(
                            "INSERT OR IGNORE INTO likes(user_id,post_id) VALUES(?,?)",
                            (my_id, post["id"])
                        )
                    if post["user_id"] != my_id:
                        notify(post["user_id"], f"@{my_name} postingizga layk bosdi.")
                    st.rerun()

            with st.expander("Izohlar"):
                with conn() as db:
                    comments = db.execute("""
                        SELECT comments.text, users.username
                        FROM comments JOIN users ON users.id=comments.user_id
                        WHERE comments.post_id=? ORDER BY comments.id
                    """, (post["id"],)).fetchall()

                for comment in comments:
                    st.write(f"**@{comment['username']}:** {comment['text']}")

                comment_text = st.text_input(
                    "Izoh yozing", key=f"comment{post['id']}"
                )
                if st.button("Yuborish", key=f"send{post['id']}"):
                    if comment_text.strip():
                        with conn() as db:
                            db.execute(
                                "INSERT INTO comments(user_id,post_id,text) VALUES(?,?,?)",
                                (my_id, post["id"], comment_text.strip())
                            )
                        if post["user_id"] != my_id:
                            notify(post["user_id"], f"@{my_name} izoh yozdi.")
                        st.rerun()

            if post["user_id"] == my_id:
                if st.button("🗑 O‘chirish", key=f"delete{post['id']}"):
                    with conn() as db:
                        db.execute("DELETE FROM likes WHERE post_id=?", (post["id"],))
                        db.execute("DELETE FROM comments WHERE post_id=?", (post["id"],))
                        db.execute("DELETE FROM posts WHERE id=? AND user_id=?",
                                   (post["id"], my_id))
                    st.rerun()

# PROFILE
elif page == "Profilim":
    profile_id = st.session_state.profile_id or my_id
    profile = get_user(profile_id)

    if not profile:
        st.error("Profil topilmadi.")
    else:
        st.subheader("👤 @" + profile["username"])
        if profile["avatar"] and os.path.exists(profile["avatar"]):
            st.image(profile["avatar"], width=140)
        st.write(profile["bio"] or "Hozircha bio yo‘q.")

        with conn() as db:
            post_total = db.execute(
                "SELECT COUNT(*) FROM posts WHERE user_id=?", (profile_id,)
            ).fetchone()[0]

        a, b, c = st.columns(3)
        a.metric("Postlar", post_total)
        b.metric("Obunachilar", follow_count(profile_id, "following_id"))
        c.metric("Obunalar", follow_count(profile_id, "follower_id"))

        if profile_id == my_id:
            bio = st.text_area("Bio", value=profile["bio"] or "")
            avatar_file = st.file_uploader(
                "Profil rasmi", type=["jpg", "jpeg", "png", "webp"]
            )
            if st.button("Profilni saqlash"):
                avatar = profile["avatar"] or ""
                if avatar_file:
                    avatar, _ = save_upload(avatar_file)
                with conn() as db:
                    db.execute(
                        "UPDATE users SET bio=?,avatar=? WHERE id=?",
                        (bio.strip(), avatar, my_id)
                    )
                st.success("Profil saqlandi!")
                st.rerun()
        else:
            with conn() as db:
                is_following = db.execute(
                    "SELECT 1 FROM follows WHERE follower_id=? AND following_id=?",
                    (my_id, profile_id)
                ).fetchone()

            if is_following:
                if st.button("Obunani bekor qilish"):
                    with conn() as db:
                        db.execute(
                            "DELETE FROM follows WHERE follower_id=? AND following_id=?",
                            (my_id, profile_id)
                        )
                    st.rerun()
            else:
                if st.button("➕ Obuna bo‘lish"):
                    with conn() as db:
                        db.execute(
                            "INSERT OR IGNORE INTO follows(follower_id,following_id) VALUES(?,?)",
                            (my_id, profile_id)
                        )
                    notify(profile_id, f"@{my_name} sizga obuna bo‘ldi.")
                    st.rerun()

        st.divider()
        with conn() as db:
            user_posts = db.execute(
                "SELECT * FROM posts WHERE user_id=? ORDER BY id DESC",
                (profile_id,)
            ).fetchall()

        for post in user_posts:
            with st.container(border=True):
                st.write(post["text"])
                show_media(post["media"], post["media_type"])

# SEARCH
elif page == "Qidiruv":
    st.subheader("🔎 Odamlarni qidirish")
    query = st.text_input("Login yozing")

    if query.strip():
        with conn() as db:
            people = db.execute(
                "SELECT * FROM users WHERE username LIKE ? AND id!=? LIMIT 30",
                ("%" + query.strip() + "%", my_id)
            ).fetchall()

        for person in people:
            with st.container(border=True):
                st.write("👤 @" + person["username"])
                st.caption(person["bio"] or "")
                if st.button("Profilni ko‘rish", key=f"person{person['id']}"):
                    st.session_state.profile_id = person["id"]
                    st.session_state.page = "Profilim"
                    st.rerun()

# STORIES
elif page == "Hikoyalar":
    st.subheader("📸 Hikoyalar")
    story_file = st.file_uploader(
        "Rasm yoki video tanlang",
        type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"]
    )
    if st.button("Hikoya joylash"):
        if story_file:
            path, kind = save_upload(story_file)
            with conn() as db:
                db.execute(
                    "INSERT INTO stories(user_id,media,media_type) VALUES(?,?,?)",
                    (my_id, path, kind)
                )
            st.success("Hikoya joylandi!")
            st.rerun()
        else:
            st.warning("Avval fayl tanlang.")

    with conn() as db:
        stories = db.execute("""
            SELECT stories.*, users.username
            FROM stories JOIN users ON users.id=stories.user_id
            WHERE stories.created >= datetime('now','-1 day')
            ORDER BY stories.id DESC
        """).fetchall()

    for story in stories:
        with st.container(border=True):
            st.write("**@" + story["username"] + "**")
            show_media(story["media"], story["media_type"])

# MESSAGES
elif page == "Xabarlar":
    st.subheader("💬 Xabarlar")
    with conn() as db:
        people = db.execute(
            "SELECT id,username FROM users WHERE id!=? ORDER BY username",
            (my_id,)
        ).fetchall()

    if people:
        people_map = {p["username"]: p["id"] for p in people}
        selected = st.selectbox("Suhbatdosh", list(people_map))
        receiver = people_map[selected]

        with conn() as db:
            messages = db.execute("""
                SELECT * FROM messages
                WHERE (sender_id=? AND receiver_id=?)
                   OR (sender_id=? AND receiver_id=?)
                ORDER BY id
            """, (my_id, receiver, receiver, my_id)).fetchall()

        for msg in messages:
            who = "Siz" if msg["sender_id"] == my_id else "@" + selected
            st.write(f"**{who}:** {msg['text']}")

        message = st.text_input("Xabar yozing")
        if st.button("Yuborish"):
            if message.strip():
                with conn() as db:
                    db.execute(
                        "INSERT INTO messages(sender_id,receiver_id,text) VALUES(?,?,?)",
                        (my_id, receiver, message.strip())
                    )
                notify(receiver, f"@{my_name} sizga xabar yubordi.")
                st.rerun()
    else:
        st.info("Hozircha boshqa foydalanuvchilar yo‘q.")

# NOTIFICATIONS
elif page == "Bildirishnomalar":
    st.subheader("🔔 Bildirishnomalar")
    with conn() as db:
        notices = db.execute(
            "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC",
            (my_id,)
        ).fetchall()

    if not notices:
        st.info("Bildirishnomalar yo‘q.")

    for notice in notices:
        with st.container(border=True):
            st.write(notice["message"])
            st.caption(notice["created"])

    if notices and st.button("Barchasini o‘qilgan deb belgilash"):
        with conn() as db:
            db.execute(
                "UPDATE notifications SET seen=1 WHERE user_id=?",
                (my_id,)
            )
        st.success("Bajarildi!")
        st.rerun()

st.divider()
st.caption("⚡ SWER SOCIAL 3.0")
                         
