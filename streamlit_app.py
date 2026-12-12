
import streamlit as st
import sqlite3
import hashlib
import secrets
import os
from datetime import datetime, timedelta
from contextlib import contextmanager

st.set_page_config(
    page_title="SWER SOCIAL",
    page_icon="⚡",
    layout="wide"
)

DB = "swer_social_v3.db"
UPLOAD_DIR = "swer_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@contextmanager
def conn():
    db = sqlite3.connect(DB, timeout=30)
    db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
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
            avatar TEXT DEFAULT '',
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            text TEXT DEFAULT '',
            media TEXT DEFAULT '',
            media_type TEXT DEFAULT '',
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS likes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            UNIQUE(post_id,user_id)
        );

        CREATE TABLE IF NOT EXISTS comments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS follows(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            follower_id INTEGER NOT NULL,
            following_id INTEGER NOT NULL,
            UNIQUE(follower_id,following_id)
        );

        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS stories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            media TEXT NOT NULL,
            media_type TEXT NOT NULL,
            created TEXT
        );

        CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            created TEXT,
            seen INTEGER DEFAULT 0
        );
        """)


init_db()


def make_password(password):
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        200000
    ).hex()
    return salt + ":" + hashed


def check_password(password, saved):
    try:
        salt, old_hash = saved.split(":")
        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            200000
        ).hex()
        return secrets.compare_digest(new_hash, old_hash)
    except Exception:
        return False


def get_user(user_id):
    with conn() as db:
        return db.execute(
            "SELECT id,username,bio,avatar FROM users WHERE id=?",
            (user_id,)
        ).fetchone()


def save_upload(upload):
    if upload is None:
        return "", ""

    ext = os.path.splitext(upload.name)[1].lower()
    images = [".jpg", ".jpeg", ".png", ".webp"]
    videos = [".mp4", ".mov", ".webm"]

    if ext not in images + videos:
        st.error("Bu fayl turi qo‘llab-quvvatlanmaydi.")
        return "", ""

    if upload.size > 50 * 1024 * 1024:
        st.error("Fayl 50 MB dan katta.")
        return "", ""

    filename = secrets.token_hex(16) + ext
    path = os.path.join(UPLOAD_DIR, filename)

    with open(path, "wb") as file:
        file.write(upload.getbuffer())

    kind = "video" if ext in videos else "image"
    return path, kind


def show_media(path, kind):
    if not path or not os.path.exists(path):
        return

    if kind == "video":
        st.video(path)
    elif kind == "image":
        st.image(path, use_container_width=True)


def send_notification(user_id, message):
    with conn() as db:
        db.execute(
            """INSERT INTO notifications(user_id,message,created)
               VALUES(?,?,?)""",
            (user_id, message, datetime.now().isoformat())
        )


def following(me, other):
    with conn() as db:
        result = db.execute(
            """SELECT id FROM follows
               WHERE follower_id=? AND following_id=?""",
            (me, other)
        ).fetchone()
    return result is not None


def count_followers(user_id):
    with conn() as db:
        return db.execute(
            "SELECT COUNT(*) FROM follows WHERE following_id=?",
            (user_id,)
        ).fetchone()[0]


def count_following(user_id):
    with conn() as db:
        return db.execute(
            "SELECT COUNT(*) FROM follows WHERE follower_id=?",
            (user_id,)
        ).fetchone()[0]


if "user_id" not in st.session_state:
    st.session_state.user_id = None

if "page" not in st.session_state:
    st.session_state.page = "Bosh sahifa"

if "profile_id" not in st.session_state:
    st.session_state.profile_id = None

if "chat_id" not in st.session_state:
    st.session_state.chat_id = None


st.markdown("""
<style>
.stApp {
    background-color: #080808;
    color: white;
}
[data-testid="stSidebar"] {
    background-color: #111111;
}
h1,h2,h3,h4,p,label {
    color: white !important;
}
.stButton button {
    background: #202020;
    color: white;
    border: 1px solid #444;
    border-radius: 12px;
    min-height: 40px;
}
.stButton button:hover {
    background: #383838;
    border-color: white;
}
[data-testid="stMetric"] {
    background: #151515;
    padding: 12px;
    border-radius: 12px;
}
hr {
    border-color: #333;
}
</style>
""", unsafe_allow_html=True)
# ==============================
# SWER SOCIAL 3.0 — 2-QISM
# ==============================

st.title("⚡ SWER SOCIAL")
st.caption("Do‘stlar bilan bog‘laning va yangiliklarni ulashing")

# RO‘YXATDAN O‘TISH VA KIRISH
if st.session_state.user_id is None:

    tab1, tab2 = st.tabs(["Kirish", "Ro‘yxatdan o‘tish"])

    with tab1:
        st.subheader("Hisobingizga kiring")
        login_user = st.text_input("Login", key="login_user")
        login_pass = st.text_input(
            "Parol", type="password", key="login_pass"
        )

        if st.button("Kirish", use_container_width=True):
            with conn() as db:
                result = db.execute(
                    "SELECT id, password FROM users WHERE username=?",
                    (login_user.strip(),)
                ).fetchone()

            if result and check_password(login_pass, result[1]):
                st.session_state.user_id = result[0]
                st.session_state.page = "🏠 Bosh sahifa"
                st.rerun()
            else:
                st.error("Login yoki parol noto‘g‘ri.")

    with tab2:
        st.subheader("Yangi hisob yaratish")
        new_user = st.text_input("Yangi login", key="new_user")
        new_pass = st.text_input(
            "Yangi parol", type="password", key="new_pass"
        )
        confirm_pass = st.text_input(
            "Parolni takrorlang", type="password", key="confirm_pass"
        )

        if st.button("Hisob yaratish", use_container_width=True):
            if not new_user.strip() or not new_pass:
                st.warning("Barcha maydonlarni to‘ldiring.")
            elif len(new_user.strip()) < 3:
                st.warning("Login kamida 3 ta belgidan iborat bo‘lsin.")
            elif len(new_pass) < 6:
                st.warning("Parol kamida 6 ta belgidan iborat bo‘lsin.")
            elif new_pass != confirm_pass:
                st.error("Parollar bir xil emas.")
            else:
                try:
                    with conn() as db:
                        db.execute(
                            """INSERT INTO users
                            (username, password, display_name, bio, avatar)
                            VALUES (?, ?, ?, ?, ?)""",
                            (
                                new_user.strip(),
                                make_password(new_pass),
                                new_user.strip(),
                                "",
                                ""
                            )
                        )
                    st.success("Hisob yaratildi! Endi kiring.")
                except sqlite3.IntegrityError:
                    st.error("Bu login band. Boshqa login tanlang.")

    st.stop()


# FOYDALANUVCHI MA’LUMOTLARI
me = get_user(st.session_state.user_id)

if not me:
    st.session_state.user_id = None
    st.rerun()

my_id = me["id"]
my_name = me["username"]
my_bio = me["bio"] or ""
my_avatar = me["avatar"] or ""


# YON MENYU
with st.sidebar:
    st.markdown("## ⚡ SWER SOCIAL")
    st.caption("Sizning ijtimoiy tarmog‘ingiz")

    menu_items = [
        "🏠 Bosh sahifa",
        "➕ Post yaratish",
        "👤 Profilim",
        "🔎 Qidiruv",
        "📸 Hikoyalar",
        "💬 Xabarlar",
        "🔔 Bildirishnomalar"
    ]

    selected_page = st.radio(
        "Menyu",
        menu_items,
        key="main_menu"
    )

    st.session_state.page = selected_page

    st.divider()
    st.write("👤", my_name)

    if st.button("Chiqish", use_container_width=True):
        st.session_state.user_id = None
        st.session_state.page = "🏠 Bosh sahifa"
        st.rerun()


page = st.session_state.page


# ==============================
# BOSH SAHIFA
# ==============================

if page == "🏠 Bosh sahifa":

    st.subheader("🏠 Yangiliklar")

    with st.container(border=True):
        st.markdown("### Yangi post")
        quick_caption = st.text_input(
            "Nima yangilik?",
            key="quick_caption"
        )
        quick_file = st.file_uploader(
            "Rasm yoki video",
            type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"],
            key="quick_file"
        )

        if st.button("Ulashish", use_container_width=True):
            if quick_file is None:
                st.warning("Post uchun rasm yoki video tanlang.")
            else:
                saved_path, media_type = save_upload(quick_file)

                if saved_path:
                    with conn() as db:
                        db.execute(
                            """INSERT INTO posts
                            (user_id, caption, media, media_type)
                            VALUES (?, ?, ?, ?)""",
                            (my_id, quick_caption, saved_path, media_type)
                        )
                    st.success("Postingiz joylandi!")
                    st.rerun()

    st.divider()

    with conn() as db:
        posts = db.execute(
            """
            SELECT
                posts.id,
                posts.user_id,
                posts.caption,
                posts.media,
                posts.media_type,
                posts.created_at,
                users.username,
                users.avatar
            FROM posts
            JOIN users ON users.id = posts.user_id
            ORDER BY posts.id DESC
            LIMIT 50
            """
        ).fetchall()

    if not posts:
        st.info("Hozircha postlar yo‘q. Birinchi postni joylang!")

    for post in posts:
        post_id = post[0]
        author_id = post[1]
        caption = post[2] or ""
        media = post[3]
        media_type = post[4]
        created_at = post[5]
        author_name = post[6]
        author_avatar = post[7]

        with st.container(border=True):

            col1, col2 = st.columns([1, 5])

            with col1:
                if author_avatar and os.path.exists(author_avatar):
                    st.image(author_avatar, width=55)
                else:
                    st.markdown("👤")

            with col2:
                if st.button(
                    "@" + author_name,
                    key=f"profile_{post_id}"
                ):
                    st.session_state.profile_id = author_id
                    st.session_state.page = "👤 Profilim"
                    st.rerun()

                st.caption(str(created_at or ""))

            if caption:
                st.write(caption)

            if media and os.path.exists(media):
                show_media(media, media_type)

            with conn() as db:
                like_count = db.execute(
                    "SELECT COUNT(*) FROM likes WHERE post_id=?",
                    (post_id,)
                ).fetchone()[0]

                already_liked = db.execute(
                    "SELECT id FROM likes WHERE post_id=? AND user_id=?",
                    (post_id, my_id)
                ).fetchone()

                comments = db.execute(
                    """
                    SELECT comments.text, users.username
                    FROM comments
                    JOIN users ON users.id = comments.user_id
                    WHERE comments.post_id=?
                    ORDER BY comments.id ASC
                    """,
                    (post_id,)
                ).fetchall()

            like_col, comment_col = st.columns(2)

            with like_col:
                if already_liked:
                    if st.button(
                        f"❤️ {like_count} Yoqdi",
                        key=f"unlike_{post_id}"
                    ):
                        with conn() as db:
                            db.execute(
                                "DELETE FROM likes WHERE post_id=? AND user_id=?",
                                (post_id, my_id)
                            )
                        st.rerun()
                else:
                    if st.button(
                        f"🤍 {like_count} Yoqdi",
                        key=f"like_{post_id}"
                    ):
                        with conn() as db:
                            db.execute(
                                "INSERT INTO likes (post_id, user_id) VALUES (?, ?)",
                                (post_id, my_id)
                            )

                        if author_id != my_id:
                            send_notification(
                                author_id,
                                my_name + " postingizga layk bosdi."
                            )
                        st.rerun()

            with comment_col:
                st.write(f"💬 {len(comments)} izoh")

            with st.expander("Izohlarni ko‘rish va yozish"):
                for comment_text, comment_user in comments:
                    st.write(f"**@{comment_user}:** {comment_text}")

                new_comment = st.text_input(
                    "Izoh yozing",
                    key=f"comment_text_{post_id}"
                )

                if st.button(
                    "Yuborish",
                    key=f"send_comment_{post_id}"
                ):
                    if new_comment.strip():
                        with conn() as db:
                            db.execute(
                                """INSERT INTO comments
                                (post_id, user_id, text)
                                VALUES (?, ?, ?)""",
                                (post_id, my_id, new_comment.strip())
                            )

                        if author_id != my_id:
                            send_notification(
                                author_id,
                                my_name + " postingizga izoh yozdi."
                            )
                        st.rerun()

            if author_id == my_id:
                if st.button(
                    "🗑 Postni o‘chirish",
                    key=f"delete_post_{post_id}"
                ):
                    with conn() as db:
                        db.execute(
                            "DELETE FROM likes WHERE post_id=?",
                            (post_id,)
                        )
                        db.execute(
                            "DELETE FROM comments WHERE post_id=?",
                            (post_id,)
                        )
                        db.execute(
                            "DELETE FROM posts WHERE id=? AND user_id=?",
                            (post_id, my_id)
                        )
                    st.success("Post o‘chirildi.")
                    st.rerun()


# ==============================
# 2-QISM TUGADI
# ==============================
# ==============================
# SWER SOCIAL 3.0 — 3-QISM
# ==============================


# ==============================
# POST YARATISH
# ==============================

if page == "➕ Post yaratish":

    st.subheader("➕ Yangi post")

    caption = st.text_area(
        "Nima haqida yozmoqchisiz?",
        placeholder="Yangiliklaringizni yozing..."
    )

    upload = st.file_uploader(
        "Rasm yoki video tanlang",
        type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"],
        key="new_post_upload"
    )

    if st.button("🚀 Postni joylash", use_container_width=True):

        if not caption.strip() and upload is None:
            st.warning("Matn yoki media tanlang.")
        else:
            media_path = ""
            media_type = ""

            if upload is not None:
                media_path, media_type = save_upload(upload)

            with conn() as db:
                db.execute(
                    """
                    INSERT INTO posts
                    (user_id, text, media, media_type)
                    VALUES (?, ?, ?, ?)
                    """,
                    (my_id, caption.strip(), media_path, media_type)
                )

            st.success("Postingiz joylandi!")
            st.rerun()


# ==============================
# PROFIL
# ==============================

if page == "👤 Profilim":

    profile_id = st.session_state.profile_id or my_id

    with conn() as db:
        profile_data = db.execute(
            """
            SELECT id, username, bio, avatar
            FROM users
            WHERE id=?
            """,
            (profile_id,)
        ).fetchone()

    if not profile_data:
        st.error("Foydalanuvchi topilmadi.")
    else:
        profile_user_id = profile_data[0]
        profile_name = profile_data[1]
        profile_bio = profile_data[2] or ""
        profile_avatar = profile_data[3] or ""

        st.subheader("👤 @" + profile_name)

        if profile_avatar and os.path.exists(profile_avatar):
            st.image(profile_avatar, width=150)
        else:
            st.markdown("### 👤")

        st.write(profile_bio or "Hozircha ma’lumot yo‘q.")

        followers = count_followers(profile_user_id)
        following_count = count_following(profile_user_id)

        with conn() as db:
            post_count = db.execute(
                "SELECT COUNT(*) FROM posts WHERE user_id=?",
                (profile_user_id,)
            ).fetchone()[0]

        col1, col2, col3 = st.columns(3)
        col1.metric("Postlar", post_count)
        col2.metric("Obunachilar", followers)
        col3.metric("Obunalar", following_count)

        if profile_user_id == my_id:

            st.divider()
            st.markdown("### ✏️ Profilni tahrirlash")

            new_bio = st.text_area(
                "O‘zingiz haqingizda",
                value=my_bio
            )

            new_avatar = st.file_uploader(
                "Profil rasmi",
                type=["jpg", "jpeg", "png", "webp"],
                key="profile_avatar_upload"
            )

            if st.button("Saqlash", use_container_width=True):

                avatar_path = my_avatar

                if new_avatar is not None:
                    saved_path, saved_type = save_upload(new_avatar)
                    if saved_path:
                        avatar_path = saved_path

                with conn() as db:
                    db.execute(
                        """
                        UPDATE users
                        SET bio=?, avatar=?
                        WHERE id=?
                        """,
                        (new_bio.strip(), avatar_path, my_id)
                    )

                st.success("Profil yangilandi!")
                st.rerun()

        else:
            is_following = following(my_id, profile_user_id)

            if is_following:
                if st.button("Obunani bekor qilish"):
                    with conn() as db:
                        db.execute(
                            """
                            DELETE FROM follows
                            WHERE follower_id=? AND following_id=?
                            """,
                            (my_id, profile_user_id)
                        )
                    st.rerun()
            else:
                if st.button("➕ Obuna bo‘lish"):
                    with conn() as db:
                        db.execute(
                            """
                            INSERT OR IGNORE INTO follows
                            (follower_id, following_id)
                            VALUES (?, ?)
                            """,
                            (my_id, profile_user_id)
                        )

                    send_notification(
                        profile_user_id,
                        my_name + " sizga obuna bo‘ldi."
                    )
                    st.rerun()

        st.divider()
        st.markdown("### 📷 Postlar")

        with conn() as db:
            user_posts = db.execute(
                """
                SELECT id, text, media, media_type, created
                FROM posts
                WHERE user_id=?
                ORDER BY id DESC
                """,
                (profile_user_id,)
            ).fetchall()

        if not user_posts:
            st.info("Hozircha postlar yo‘q.")

        for post in user_posts:
            with st.container(border=True):
                if post[1]:
                    st.write(post[1])

                if post[2] and os.path.exists(post[2]):
                    show_media(post[2], post[3])

                st.caption(str(post[4] or ""))


# ==============================
# FOYDALANUVCHILARNI QIDIRISH
# ==============================

if page == "🔎 Qidiruv":

    st.subheader("🔎 Foydalanuvchilar")

    search_text = st.text_input(
        "Login bo‘yicha qidiring",
        placeholder="Masalan: sherzod"
    )

    if search_text.strip():

        with conn() as db:
            results = db.execute(
                """
                SELECT id, username, bio, avatar
                FROM users
                WHERE username LIKE ? AND id != ?
                ORDER BY username
                LIMIT 30
                """,
                ("%" + search_text.strip() + "%", my_id)
            ).fetchall()

        if not results:
            st.info("Foydalanuvchi topilmadi.")

        for person in results:
            with st.container(border=True):
                col1, col2 = st.columns([1, 4])

                with col1:
                    if person[3] and os.path.exists(person[3]):
                        st.image(person[3], width=65)
                    else:
                        st.write("👤")

                with col2:
                    st.write("**@" + person[1] + "**")
                    st.caption(person[2] or "")

                    if st.button(
                        "Profilni ko‘rish",
                        key=f"search_profile_{person[0]}"
                    ):
                        st.session_state.profile_id = person[0]
                        st.session_state.page = "👤 Profilim"
                        st.rerun()


# ==============================
# HIKOYALAR
# ==============================

if page == "📸 Hikoyalar":

    st.subheader("📸 Hikoyalar")

    story_upload = st.file_uploader(
        "Rasm yoki video tanlang",
        type=["jpg", "jpeg", "png", "webp", "mp4", "mov", "webm"],
        key="story_upload"
    )

    if st.button("Hikoya joylash", use_container_width=True):

        if story_upload is None:
            st.warning("Avval rasm yoki video tanlang.")
        else:
            story_path, story_type = save_upload(story_upload)

            if story_path:
                with conn() as db:
                    db.execute(
                        """
                        INSERT INTO stories
                        (user_id, media, media_type)
                        VALUES (?, ?, ?)
                        """,
                        (my_id, story_path, story_type)
                    )

                st.success("Hikoya joylandi!")
                st.rerun()

    st.divider()

    with conn() as db:
        stories = db.execute(
            """
            SELECT stories.id, stories.user_id,
                   stories.media, stories.media_type,
                   stories.created, users.username
            FROM stories
            JOIN users ON users.id=stories.user_id
            WHERE datetime(stories.created) >=
                  datetime('now', '-1 day')
            ORDER BY stories.id DESC
            """
        ).fetchall()

    if not stories:
        st.info("Hozircha hikoyalar yo‘q.")

    for story in stories:
        with st.container(border=True):
            st.markdown("**@" + story[5] + "**")
            if story[2] and os.path.exists(story[2]):
                show_media(story[2], story[3])
            st.caption(str(story[4] or ""))


# ==============================
# XABARLAR
# ==============================

if page == "💬 Xabarlar":

    st.subheader("💬 Shaxsiy xabarlar")

    with conn() as db:
        people = db.execute(
            """
            SELECT id, username
            FROM users
            WHERE id != ?
            ORDER BY username
            """,
            (my_id,)
        ).fetchall()

    if not people:
        st.info("Hozircha boshqa foydalanuvchilar yo‘q.")
    else:
        person_options = {
            "@" + person[1]: person[0]
            for person in people
        }

        selected_person = st.selectbox(
            "Kimga yozmoqchisiz?",
            list(person_options.keys())
        )

        receiver_id = person_options[selected_person]

        with conn() as db:
            chat_messages = db.execute(
                """
                SELECT sender_id, text, created
                FROM messages
                WHERE
                    (sender_id=? AND receiver_id=?)
                    OR
                    (sender_id=? AND receiver_id=?)
                ORDER BY id ASC
                """,
                (my_id, receiver_id, receiver_id, my_id)
            ).fetchall()

        st.markdown("### Suhbat")

        for message in chat_messages:
            if message[0] == my_id:
                st.markdown("**Siz:** " + message[1])
            else:
                st.markdown(
                    "**" + selected_person + ":** " + message[1]
                )

            st.caption(str(message[2] or ""))

        message_text = st.text_input(
            "Xabar yozing",
            key="private_message"
        )

        if st.button("📨 Yuborish", use_container_width=True):

            if message_text.strip():
                with conn() as db:
                    db.execute(
                        """
                        INSERT INTO messages
                        (sender_id, receiver_id, text)
                        VALUES (?, ?, ?)
                        """,
                        (my_id, receiver_id, message_text.strip())
                    )

                send_notification(
                    receiver_id,
                    my_name + " sizga xabar yubordi."
                )

                st.rerun()


# ==============================
# BILDIRISHNOMALAR
# ==============================

if page == "🔔 Bildirishnomalar":

    st.subheader("🔔 Bildirishnomalar")

    with conn() as db:
        notifications = db.execute(
            """
            SELECT id, message, created, seen
            FROM notifications
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT 50
            """,
            (my_id,)
        ).fetchall()

    if not notifications:
        st.info("Hozircha bildirishnomalar yo‘q.")

    for notice in notifications:
        with st.container(border=True):
            if not notice[3]:
                st.markdown("🔵 **" + notice[1] + "**")
            else:
                st.write(notice[1])

            st.caption(str(notice[2] or ""))

    if notifications:
        if st.button("Barchasini o‘qilgan deb belgilash"):
            with conn() as db:
                db.execute(
                    """
                    UPDATE notifications
                    SET seen=1
                    WHERE user_id=?
                    """,
                    (my_id,)
                )

            st.success("Barchasi o‘qildi.")
            st.rerun()


# ==============================
# PASTKI QISM
# ==============================

st.divider()

st.caption(
    "⚡ SWER SOCIAL 3.0 | Hamjamiyat bilan bog‘laning"
)
