
import streamlit as st
import sqlite3
import hashlib
import secrets
from datetime import datetime, timedelta

st.set_page_config(
    page_title="SWER SOCIAL",
    page_icon="⚡",
    layout="wide"
)

DB = "swer_social.db"


# ================= DATABASE =================

def connect():
    db = sqlite3.connect(DB, timeout=20)
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init_db():
    with connect() as db:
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
        db.commit()


init_db()


# ================= HELPERS =================

def now():
    return datetime.now().isoformat(timespec="seconds")


def notify(receiver, sender, message):
    if receiver == sender:
        return
    with connect() as db:
        db.execute("""
        INSERT INTO notifications(receiver,sender,message,created)
        VALUES(?,?,?,?)
        """, (receiver, sender, message, now()))


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        200000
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
    hashed = hash_password(password, salt)

    try:
        with connect() as db:
            db.execute("""
            INSERT INTO users(username,password,salt,joined)
            VALUES(?,?,?,?)
            """, (username, hashed, salt, now()))
        return True, "Akkaunt yaratildi!"
    except sqlite3.IntegrityError:
        return False, "Bu username band."


def login(username, password):
    with connect() as db:
        row = db.execute("""
        SELECT password,salt FROM users WHERE username=?
        """, (username.strip(),)).fetchone()

    if not row:
        return False

    return secrets.compare_digest(
        hash_password(password, row[1]),
        row[0]
    )


def users():
    with connect() as db:
        return [
            r[0] for r in db.execute(
                "SELECT username FROM users ORDER BY username"
            ).fetchall()
        ]


def profile(username):
    with connect() as db:
        return db.execute("""
        SELECT username,bio,avatar,joined
        FROM users WHERE username=?
        """, (username,)).fetchone()


def counts(username):
    with connect() as db:
        followers = db.execute(
            "SELECT COUNT(*) FROM follows WHERE following=?",
            (username,)
        ).fetchone()[0]

        following = db.execute(
            "SELECT COUNT(*) FROM follows WHERE follower=?",
            (username,)
        ).fetchone()[0]

        posts = db.execute(
            "SELECT COUNT(*) FROM posts WHERE username=?",
            (username,)
        ).fetchone()[0]

    return posts, followers, following


# ================= POSTS =================

def add_post(username, content):
    with connect() as db:
        db.execute("""
        INSERT INTO posts(username,content,created)
        VALUES(?,?,?)
        """, (username, content, now()))


def get_posts(search="", only_followed=False, username=""):
    with connect() as db:
        if only_followed:
            return db.execute("""
            SELECT p.id,p.username,p.content,p.created,
            (SELECT COUNT(*) FROM likes WHERE post_id=p.id)
            FROM posts p
            WHERE p.username IN (
                SELECT following FROM follows WHERE follower=?
            ) OR p.username=?
            ORDER BY p.id DESC
            """, (username, username)).fetchall()

        return db.execute("""
        SELECT p.id,p.username,p.content,p.created,
        (SELECT COUNT(*) FROM likes WHERE post_id=p.id)
        FROM posts p
        WHERE p.content LIKE ? OR p.username LIKE ?
        ORDER BY p.id DESC
        """, (f"%{search}%", f"%{search}%")).fetchall()


def delete_post(post_id, username):
    with connect() as db:
        row = db.execute(
            "SELECT id FROM posts WHERE id=? AND username=?",
            (post_id, username)
        ).fetchone()

        if row:
            db.execute("DELETE FROM likes WHERE post_id=?", (post_id,))
            db.execute("DELETE FROM comments WHERE post_id=?", (post_id,))
            db.execute("DELETE FROM posts WHERE id=?", (post_id,))


def toggle_like(post_id, username):
    with connect() as db:
        row = db.execute("""
        SELECT 1 FROM likes WHERE post_id=? AND username=?
        """, (post_id, username)).fetchone()

        if row:
            db.execute("""
            DELETE FROM likes WHERE post_id=? AND username=?
            """, (post_id, username))
        else:
            db.execute("""
            INSERT OR IGNORE INTO likes VALUES(?,?)
            """, (post_id, username))

            author = db.execute(
                "SELECT username FROM posts WHERE id=?",
                (post_id,)
            ).fetchone()

            if author:
                notify(author[0], username, "❤️ Postingizga like bosdi")


def liked(post_id, username):
    with connect() as db:
        return db.execute("""
        SELECT 1 FROM likes WHERE post_id=? AND username=?
        """, (post_id, username)).fetchone() is not None


def add_comment(post_id, username, content):
    with connect() as db:
        author = db.execute(
            "SELECT username FROM posts WHERE id=?",
            (post_id,)
        ).fetchone()

        db.execute("""
        INSERT INTO comments(post_id,username,content,created)
        VALUES(?,?,?,?)
        """, (post_id, username, content, now()))

    if author:
        notify(author[0], username, "💬 Postingizga izoh yozdi")


def get_comments(post_id):
    with connect() as db:
        return db.execute("""
        SELECT username,content,created
        FROM comments WHERE post_id=?
        ORDER BY id DESC
        """, (post_id,)).fetchall()


# ================= FOLLOW =================

def follow(username, target):
    if username == target:
        return

    with connect() as db:
        row = db.execute("""
        SELECT 1 FROM follows
        WHERE follower=? AND following=?
        """, (username, target)).fetchone()

        if row:
            db.execute("""
            DELETE FROM follows
            WHERE follower=? AND following=?
            """, (username, target))
        else:
            db.execute("""
            INSERT OR IGNORE INTO follows VALUES(?,?)
            """, (username, target))
            notify(target, username, "➕ Sizga obuna bo‘ldi")


def is_following(username, target):
    with connect() as db:
        return db.execute("""
        SELECT 1 FROM follows
        WHERE follower=? AND following=?
        """, (username, target)).fetchone() is not None


# ================= STORIES =================

def add_story(username, content):
    with connect() as db:
        db.execute("""
        INSERT INTO stories(username,content,created)
        VALUES(?,?,?)
        """, (username, content, now()))


def get_stories():
    limit = (datetime.now() - timedelta(hours=24)).isoformat()
    with connect() as db:
        return db.execute("""
        SELECT username,content,created
        FROM stories WHERE created>?
        ORDER BY id DESC
        """, (limit,)).fetchall()


# ================= CHAT =================

def send_message(sender, receiver, content):
    with connect() as db:
        db.execute("""
        INSERT INTO messages(sender,receiver,content,created)
        VALUES(?,?,?,?)
        """, (sender, receiver, content, now()))

    notify(receiver, sender, "💬 Sizga yangi xabar yubordi")


def get_messages(user1, user2):
    with connect() as db:
        return db.execute("""
        SELECT sender,receiver,content,created
        FROM messages
        WHERE (sender=? AND receiver=?)
        OR (sender=? AND receiver=?)
        ORDER BY id ASC
        """, (user1, user2, user2, user1)).fetchall()


# ================= NOTIFICATIONS =================

def get_notifications(username):
    with connect() as db:
        return db.execute("""
        SELECT id,sender,message,created,seen
        FROM notifications
        WHERE receiver=?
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

    st.markdown('<div class="brand">⚡ SWER SOCIAL</div>',
                unsafe_allow_html=True)
    st.caption("CONNECT • SHARE • DISCOVER")

    tab1, tab2 = st.tabs(["🔐 Kirish", "➕ Ro‘yxatdan o‘tish"])

    with tab1:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Parol", type="password")
            login_btn = st.form_submit_button("Kirish")

            if login_btn:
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
            reg_btn = st.form_submit_button("Akkaunt yaratish")

            if reg_btn:
                if new_pass != confirm:
                    st.error("Parollar mos emas.")
                else:
                    ok, message = register(new_user, new_pass)
                    if ok:
                        st.success(message)
                    else:
                        st.error(message)

    st.stop()


# ================= MAIN APP =================

me = st.session_state.user

with st.sidebar:
    st.markdown("## ⚡ SWER SOCIAL")
    st.write("👤 " + me)
    st.divider()

    page = st.radio(
        "MENYU",
        [
            "🏠 Bosh sahifa",
            "⭕ Stories",
            "🌍 Explore",
            "👤 Profil",
            "💬 Chat",
            "🔔 Bildirishnomalar"
        ]
    )

    st.divider()

    if st.button("🚪 Chiqish", use_container_width=True):
        st.session_state.user = ""
        st.rerun()


# ================= HOME =================

if page == "🏠 Bosh sahifa":

    st.markdown('<div class="brand">⚡ SWER SOCIAL</div>',
                unsafe_allow_html=True)
    st.caption("Your social world")

    st.subheader("📝 Yangi post")

    with st.form("post_form", clear_on_submit=True):
        content = st.text_area(
            "Nima haqida yozmoqchisiz?",
            max_chars=2000
        )
        submit = st.form_submit_button("🚀 Joylash")

        if submit:
            if content.strip():
                add_post(me, content.strip())
                st.success("Post joylandi!")
                st.rerun()
            else:
                st.warning("Post yozing.")

    st.divider()

    search = st.text_input("🔎 Postlarni qidirish")

    feed = st.radio(
        "Lenta",
        ["🌍 Hamma postlar", "👥 Obunalarim"],
        horizontal=True
    )

    posts = get_posts(
        search,
        feed == "👥 Obunalarim",
        me
    )

    for p in posts:
        pid, author, text, created, likes = p

        with st.container(border=True):
            st.markdown(f"**👤 {author}**")
            st.caption(created)
            st.write(text)
            st.caption(f"❤️ {likes}")

            c1, c2, c3 = st.columns(3)

            with c1:
                label = "❤️ Like" if not liked(pid, me) else "💔 Unlike"
                if st.button(label, key=f"like{pid}"):
                    toggle_like(pid, me)
                    st.rerun()

            with c2:
                if author != me:
                    if st.button("👤 Profil", key=f"prof{pid}"):
                        st.session_state.view_profile = author
                        st.session_state.open_profile = True
                        st.rerun()

            with c3:
                if author == me:
                    if st.button("🗑 O‘chirish", key=f"del{pid}"):
                        delete_post(pid, me)
                        st.rerun()

            with st.expander(f"💬 Izohlar ({len(get_comments(pid))})"):
                for comment in get_comments(pid):
                    st.markdown(
                        f"**{comment[0]}:** {comment[1]}"
                    )

                with st.form(f"comment{pid}", clear_on_submit=True):
                    comment = st.text_input("Izoh yozing")
                    send = st.form_submit_button("Yuborish")

                    if send and comment.strip():
                        add_comment(pid, me, comment.strip())
                        st.rerun()


# ================= STORIES =================

elif page == "⭕ Stories":

    st.title("⭕ SWER STORIES")
    st.caption("Stories 24 soatdan keyin avtomatik yo‘qoladi.")

    with st.form("story_form", clear_on_submit=True):
        story = st.text_area("Hikoyangizni yozing", max_chars=500)
        send = st.form_submit_button("➕ Story joylash")

        if send:
            if story.strip():
                add_story(me, story.strip())
                st.success("Story joylandi!")
                st.rerun()

    st.divider()
    st.subheader("🌍 Faol Stories")

    for story in get_stories():
        with st.container(border=True):
            st.markdown(f"**⭕ {story[0]}**")
            st.write(story[1])
            st.caption(story[2])


# ================= EXPLORE =================

elif page == "🌍 Explore":

    st.title("🌍 SWER EXPLORE")
    st.caption("Yangi odamlarni toping.")

    search_user = st.text_input("🔎 Username qidirish")

    all_users = users()

    for username in all_users:
        if username == me:
            continue

        if search_user.lower() not in username.lower():
            continue

        with st.container(border=True):
            st.markdown(f"### 👤 {username}")

            info = profile(username)
            if info:
                st.write(info[1] or "Bio hali yozilmagan.")

            a, b = st.columns(2)

            with a:
                label = (
                    "➖ Obunani bekor qilish"
                    if is_following(me, username)
                    else "➕ Obuna bo‘lish"
                )

                if st.button(label, key=f"follow{username}"):
                    follow(me, username)
                    st.rerun()

            with b:
                if st.button("💬 Xabar", key=f"chat{username}"):
                    st.session_state.chat_target = username
                    st.session_state.open_chat = True
                    st.rerun()


# ================= PROFILE =================

elif page == "👤 Profil":

    target = me

    if st.session_state.get("open_profile", False):
        target = st.session_state.get("view_profile", me)

    info = profile(target)

    if info:
        posts_count, followers, following_count = counts(target)

        st.title("👤 " + target)

        if info[2]:
            st.image(info[2], width=120)

        st.write(info[1] or "Bio mavjud emas.")

        a, b, c = st.columns(3)
        a.metric("Postlar", posts_count)
        b.metric("Obunachilar", followers)
        c.metric("Obunalar", following_count)

        if target != me:
            if st.button(
                "➖ Obunani bekor qilish"
                if is_following(me, target)
                else "➕ Obuna bo‘lish"
            ):
                follow(me, target)
                st.rerun()

            if st.button("💬 Xabar yozish"):
                st.session_state.chat_target = target
                st.session_state.open_chat = True
                st.rerun()

            if st.button("⬅ Orqaga"):
                st.session_state.open_profile = False
                st.rerun()

        else:
            st.subheader("⚙️ Profilni tahrirlash")

            with st.form("edit_profile"):
                bio_text = st.text_area("Bio", value=info[1] or "")
                avatar = st.text_input(
                    "Avatar rasmi URL",
                    value=info[2] or ""
                )

                save = st.form_submit_button("💾 Saqlash")

                if save:
                    with connect() as db:
                        db.execute("""
                        UPDATE users SET bio=?,avatar=?
                        WHERE username=?
                        """, (bio_text, avatar, me))
                    st.success("Profil yangilandi!")
                    st.rerun()

        st.divider()
        st.subheader("📝 Postlari")

        for p in get_posts():
            if p[1] == target:
                with st.container(border=True):
                    st.write(p[2])
                    st.caption(p[3])


# ================= CHAT =================

elif page == "💬 Chat":

    st.title("💬 SWER CHAT")

    other_users = [u for u in users() if u != me]

    if not other_users:
        st.info("Hali boshqa foydalanuvchilar yo‘q.")
    else:
        default = st.session_state.get("chat_target", other_users[0])

        if default not in other_users:
            default = other_users[0]

        target = st.selectbox(
            "Suhbatdoshni tanlang",
            other_users,
            index=other_users.index(default)
        )

        st.session_state.chat_target = target

        st.divider()

        for msg in get_messages(me, target):
            sender, receiver, text
