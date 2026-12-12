
import streamlit as st
import sqlite3
import hashlib
import secrets
import os
from datetime import datetime, timedelta

# =========================
# SWER SOCIAL 3.0
# =========================

st.set_page_config(
    page_title="SWER SOCIAL",
    page_icon="⚡",
    layout="wide"
)

DB = "swer_social.db"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# =========================
# DATABASE
# =========================

def conn():
    return sqlite3.connect(DB, timeout=20)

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
            user_id INTEGER,
            text TEXT,
            media TEXT DEFAULT '',
            media_type TEXT DEFAULT '',
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS likes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER,
            user_id INTEGER,
            UNIQUE(post_id,user_id)
        );

        CREATE TABLE IF NOT EXISTS comments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER,
            user_id INTEGER,
            text TEXT,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS follows(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            follower_id INTEGER,
            following_id INTEGER,
            UNIQUE(follower_id,following_id)
        );

        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER,
            receiver_id INTEGER,
            text TEXT,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS stories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            media TEXT,
            media_type TEXT,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            message TEXT,
            created TEXT
        );
        """)

        # Eski ma'lumotlar bazasi bilan moslashtirish
        for table, column, definition in [
            ("users", "bio", "TEXT DEFAULT ''"),
            ("users", "avatar", "TEXT DEFAULT ''"),
            ("posts", "media", "TEXT DEFAULT ''"),
            ("posts", "media_type", "TEXT DEFAULT ''"),
            ("stories", "media", "TEXT DEFAULT ''"),
            ("stories", "media_type", "TEXT DEFAULT ''")
        ]:
            columns = [
                row[1] for row in db.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            ]
            if column not in columns:
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                )

init_db()

# =========================
# HELPERS
# =========================

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        200000
    ).hex()
    return salt + ":" + hashed

def check_password(password, saved):
    try:
        salt, old_hash = saved.split(":")
        return secrets.compare_digest(
            hash_password(password, salt).split(":")[1],
            old_hash
        )
    except Exception:
        return False

def save_upload(upload, folder):
    if upload is None:
        return ""

    ext = os.path.splitext(upload.name)[1].lower()
    allowed = {
        ".jpg", ".jpeg", ".png", ".webp",
        ".mp4", ".mov", ".webm"
    }

    if ext not in allowed:
        st.error("Bu fayl turi qo‘llab-quvvatlanmaydi.")
        return ""

    if upload.size > 50 * 1024 * 1024:
        st.error("Fayl hajmi 50 MB dan oshmasligi kerak.")
        return ""

    name = secrets.token_hex(12) + ext
    path = os.path.join(folder, name)

    with open(path, "wb") as f:
        f.write(upload.getbuffer())

    return path

def user_info(user_id):
    with conn() as db:
        return db.execute(
            "SELECT id,username,bio,avatar FROM users WHERE id=?",
            (user_id,)
        ).fetchone()

def notify(user_id, message):
    with conn() as db:
        db.execute(
            "INSERT INTO notifications(user_id,message,created) VALUES(?,?,?)",
            (user_id, message, datetime.now().isoformat())
        )

def is_following(me, other):
    with conn() as db:
        return db.execute(
            "SELECT 1 FROM follows WHERE follower_id=? AND following_id=?",
            (me, other)
        ).fetchone() is not None

def show_media(path, media_type):
    if not path or not os.path.exists(path):
        return
    if media_type == "video":
        st.video(path)
    else:
        st.image(path, use_container_width=True)

# =========================
# SESSION
# =========================

if "user_id" not in st.session_state:
    st.session_state.user_id = None

if "page" not in st.session_state:
    st.session_state.page = "Bosh sahifa"

if "chat_user" not in st.session_state:
    st.session_state.chat_user = None

# =========================
# DESIGN
# =========================

st.markdown("""
<style>
.stApp {
    background: #080808;
    color: white;
}
[data-testid="stSidebar"] {
    background: #111111;
}
h1,h2,h3,p,label {
    color: white !important;
}
.stButton button {
    background: #202020;
    color: white;
    border: 1px solid #555;
    border-radius: 12px;
    width: 100%;
}
.stButton button:hover {
    background: #333;
    border-color: white;
}
input, textarea {
    background: #151515 !important;
    color: white !important;
}
.post-card {
    background: #141414;
    padding: 16px;
    border-radius: 15px;
    border: 1px solid #292929;
    margin-bottom: 12px;
}
</style>
""", unsafe_allow_html=True)

# =========================
# LOGIN
# =========================

st.title("⚡ SWER SOCIAL")
st.caption("Your social world.")

if st.session_state.user_id is None:
    login_tab, register_tab = st.tabs(
        ["Kirish", "Ro‘yxatdan o‘tish"]
    )

    with login_tab:
        username = st.text_input("Foydalanuvchi nomi", key="login_name")
        password = st.text_input(
            "Parol", type="password", key="login_password"
        )

        if st.button("Kirish", key="login_button"):
            with conn() as db:
                user = db.execute(
                    "SELECT id,password FROM users WHERE username=?",
                    (username.strip(),)
                ).fetchone()

            if user and check_password(password, user[1]):
                st.session_state.user_id = user[0]
                st.rerun()
            else:
                st.error("Login yoki parol noto‘g‘ri.")

    with register_tab:
        new_username = st.text_input("Yangi username")
        new_password = st.text_input(
            "Yangi parol", type="password"
        )
        repeat_password = st.text_input(
            "Parolni takrorlang", type="password"
        )

        if st.button("Hisob yaratish"):
            if not new_username.strip() or len(new_password) < 6:
                st.error("Username kiriting va kamida 6 belgili parol tanlang.")
            elif new_password != repeat_password:
                st.error("Parollar mos emas.")
            else:
                try:
                    with conn() as db:
                        db.execute(
                            "INSERT INTO users(username,password) VALUES(?,?)",
                            (
                                new_username.strip(),
                                hash_password(new_password)
                            )
                        )
                    st.success("Hisob yaratildi. Endi tizimga kiring.")
                except sqlite3.IntegrityError:
                    st.error("Bu username band.")

    st.stop()

# =========================
# CURRENT USER
# =========================

me = user_info(st.session_state.user_id)

if not me:
    st.session_state.user_id = None
    st.rerun()

my_id, my_name, my_bio, my_avatar = me

# =========================
# SIDEBAR
# =========================

with st.sidebar:
    st.title("⚡ SWER")
    st.caption("SOCIAL 3.0")

    if my_avatar and os.path.exists(my_avatar):
        st.image(my_avatar, width=100)

    st.write("@" + my_name)

    pages = [
        "Bosh sahifa",
        "Stories",
        "Qidiruv",
        "Post yaratish",
        "Profil",
        "Chat",
        "Bildirishnomalar"
    ]

    for page in pages:
        if st.button(page, key="nav_" + page):
            st.session_state.page = page
            st.rerun()

    st.divider()

    if st.button("Chiqish"):
        st.session_state.user_id = None
        st.rerun()

page = st.session_state.page

# =========================
# HOME
# =========================

if page == "Bosh sahifa":
    st.header("🏠 Bosh sahifa")

    with conn() as db:
        posts = db.execute("""
            SELECT posts.id,posts.user_id,posts.text,
                   posts.media,posts.media_type,posts.created,
                   users.username,users.avatar
            FROM posts
            JOIN users ON users.id=posts.user_id
            ORDER BY posts.id DESC
        """).fetchall()

    for post in posts:
        pid, uid, text, media, media_type, created, username, avatar = post

        with st.container(border=True):
            st.subheader("@" + username)
            if avatar and os.path.exists(avatar):
                st.image(avatar, width=55)

            st.write(text)
            show_media(media, media_type)

            with conn() as db:
                liked = db.execute(
                    "SELECT 1 FROM likes WHERE post_id=? AND user_id=?",
                    (pid, my_id)
                ).fetchone()

                likes_count = db.execute(
                    "SELECT COUNT(*) FROM likes WHERE post_id=?",
                    (pid,)
                ).fetchone()[0]

            col1, col2 = st.columns(2)

            with col1:
                if st.button(
                    ("❤️" if liked else "🤍") + f" {likes_count}",
                    key=f"like_{pid}"
                ):
                    with conn() as db:
                        if liked:
                            db.execute(
                                "DELETE FROM likes WHERE post_id=? AND user_id=?",
                                (pid, my_id)
                            )
                        else:
                            db.execute(
                                "INSERT OR IGNORE INTO likes(post_id,user_id) VALUES(?,?)",
                                (pid, my_id)
                            )
                            if uid != my_id:
                                notify(uid, f"@{my_name} postingizga layk bosdi.")
                    st.rerun()

            with col2:
                if uid != my_id:
                    if st.button("Profil", key=f"profile_{pid}"):
                        st.session_state.view_profile = uid
                        st.session_state.page = "Profil"
                        st.rerun()

            with st.expander("Izohlar"):
                with conn() as db:
                    comments = db.execute("""
                        SELECT comments.text,users.username
                        FROM comments
                        JOIN users ON users.id=comments.user_id
                        WHERE comments.post_id=?
                        ORDER BY comments.id
                    """, (pid,)).fetchall()

                for comment, author in comments:
                    st.write(f"**@{author}:** {comment}")

                comment_text = st.text_input(
                    "Izoh yozing", key=f"comment_text_{pid}"
                )

                if st.button("Yuborish", key=f"comment_send_{pid}"):
                    if comment_text.strip():
                        with conn() as db:
                            db.execute(
                                "INSERT INTO comments(post_id,user_id,text,created) VALUES(?,?,?,?)",
                                (
                                    pid, my_id, comment_text.strip(),
                                    datetime.now().isoformat()
                                )
                            )
                        if uid != my_id:
                            notify(uid, f"@{my_name} postingizga izoh yozdi.")
                        st.rerun()

# =========================
# CREATE POST
# =========================

elif page == "Post yaratish":
    st.header("➕ Yangi post")

    post_text = st.text_area("Nima haqida yozmoqchisiz?")
    upload = st.file_uploader(
        "Rasm yoki video tanlang",
        type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"]
    )

    if st.button("Post joylash"):
        media = save_upload(upload, UPLOAD_DIR) if upload else ""
        media_type = (
            "video" if media.lower().endswith(
                (".mp4", ".mov", ".webm")
            ) else "image"
        ) if media else ""

        if not post_text.strip() and not media:
            st.warning("Matn yoki media qo‘shing.")
        else:
            with conn() as db:
                db.execute("""
                    INSERT INTO posts(user_id,text,media,media_type,created)
                    VALUES(?,?,?,?,?)
                """, (
                    my_id, post_text, media, media_type,
                    datetime.now().isoformat()
                ))
            st.success("Post joylandi!")
            st.rerun()

# =========================
# PROFILE
# =========================

elif page == "Profil":
    target_id = st.session_state.get("view_profile", my_id)
    profile = user_info(target_id)

    if not profile:
        st.error("Profil topilmadi.")
        st.stop()

    uid, username, bio, avatar = profile

    st.header("👤 @" + username)

    if avatar and os.path.exists(avatar):
        st.image(avatar, width=150)

    st.write(bio or "Hozircha bio yo‘q.")

    if uid != my_id:
        if is_following(my_id, uid):
            if st.button("Obunani bekor qilish"):
                with conn() as db:
                    db.execute(
                        "DELETE FROM follows WHERE follower_id=? AND following_id=?",
                        (my_id, uid)
                    )
                st.rerun()
        else:
            if st.button("➕ Obuna bo‘lish"):
                with conn() as db:
                    db.execute(
                        "INSERT OR IGNORE INTO follows(follower_id,following_id) VALUES(?,?)",
                        (my_id, uid)
                    )
                notify(uid, f"@{my_name} sizga obuna bo‘ldi.")
                st.rerun()

        if st.button("Xabar yozish"):
            st.session_state.chat_user = uid
            st.session_state.page = "Chat"
            st.rerun()

    else:
        st.subheader("Profilni tahrirlash")

        new_bio = st.text_area("Bio", value=bio or "")
        avatar_upload = st.file_uploader(
            "Profil rasmi",
            type=["jpg", "jpeg", "png", "webp"]
        )

        if st.button("Profilni saqlash"):
            new_avatar = (
                save_upload(avatar_upload, UPLOAD_DIR)
                if avatar_upload else avatar
            )

            with conn() as db:
                db.execute(
                    "UPDATE users SET bio=?,avatar=? WHERE id=?",
                    (new_bio, new_avatar, my_id)
                )

            st.success("Profil yangilandi!")
            st.rerun()

    with conn() as db:
        followers = db.execute(
            "SELECT COUNT(*) FROM follows WHERE following_id=?",
            (uid,)
        ).fetchone()[0]

        following = db.execute(
            "SELECT COUNT(*) FROM follows WHERE follower_id=?",
            (uid,)
        ).fetchone()[0]

        user_posts = db.execute(
            "SELECT id,text,media,media_type FROM posts WHERE user_id=? ORDER BY id DESC",
            (uid,)
        ).fetchall()

    a, b, c = st.columns(3)
    a.metric("Postlar", len(user_posts))
    b.metric("Obunachilar", followers)
    c.metric("Obunalar", following)

    st.subheader("Postlari")
    for pid, text, media, media_type in user_posts:
        with st.container(border=True):
            st.write(text)
            show_media(media, media_type)

# =========================
# SEARCH
# =========================

elif page == "Qidiruv":
    st.header("🔎 Foydalanuvchilar")

    search = st.text_input("Username qidiring")

    with conn() as db:
        if search.strip():
            users = db.execute(
                "SELECT id,username,bio FROM users WHERE username LIKE ? AND id<>?",
                ("%" + search.strip() + "%", my_id)
            ).fetchall()
        else:
            users = db.execute(
                "SELECT id,username,bio FROM users WHERE id<>? ORDER BY id DESC LIMIT 30",
                (my_id,)
            ).fetchall()

    for uid, username, bio in users:
        with st.container(border=True):
            st.write("@" + username)
            st.caption(bio or "Bio yo‘q")
            if st.button("Profilni ko‘rish", key=f"search_{uid}"):
                st.session_state.view_profile = uid
                st.session_state.page = "Profil"
                st.rerun()

# =========================
# STORIES
# =========================

elif page == "Stories":
    st.header("⭕ Stories")

    story_upload = st.file_uploader(
        "Story uchun rasm yoki video",
        type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"],
        key="story_upload"
    )

    if st.button("Story joylash"):
        if story_upload:
            path = save_upload(story_upload, UPLOAD_DIR)
            kind = (
                "video" if path.lower().endswith(
                    (".mp4", ".mov", ".webm")
                ) else "image"
            )
            with conn() as db:
                db.execute(
                    "INSERT INTO stories(user_id,media,media_type,created) VALUES(?,?,?,?)",
                    (my_id, path, kind, datetime.now().isoformat())
                )
            st.success("Story joylandi!")
            st.rerun()
        else:
            st.warning("Avval rasm yoki video tanlang.")

    st.divider()

    with conn() as db:
        stories = db.execute("""
            SELECT stories.media,stories.media_type,stories.created,
                   users.username,users.avatar
            FROM stories
            JOIN users ON users.id=stories.user_id
            WHERE stories.created >= ?
            ORDER BY stories.id DESC
        """, (
            (datetime.now() - timedelta(hours=24)).isoformat(),
        )).fetchall()

    for media, kind, created, username, avatar in stories:
        with st.container(border=True):
            st.write("@" + username)
            show_media(media, kind)

# =========================
# CHAT
# =========================

elif page == "Chat":
    st.header("💬 Shaxsiy chat")

    with conn() as db:
        users = db.execute(
            "SELECT id,username FROM users WHERE id<>? ORDER BY username",
            (my_id,)
        ).fetchall()

    user_map = {username: uid for uid, username in users}

    if users:
        names = list(user_map.keys())
        selected = st.selectbox("Kimga yozasiz?", names)

        receiver_id = user_map[selected]

        if st.session_state.chat_user:
            receiver_id = st.session_state.chat_user
            selected_user = user_info(receiver_id)
            if selected_user:
                selected = selected_user[1]

        st.subheader("@" + selected)
with conn() as db:
    db.execute(
        "UPDATE users SET bio=?, avatar=? WHERE id=?",
        (new_bio, new_avatar, my_id)
    )

st.success("Profil yangilandi!")
st.rerun()
 
