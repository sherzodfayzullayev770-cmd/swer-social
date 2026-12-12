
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

def conn():
    return sqlite3.connect(DB, timeout=20)

def init_db():
    with conn() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            username TEXT PRIMARY KEY,
            password TEXT,
            salt TEXT,
            bio TEXT DEFAULT ''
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
            UNIQUE(post_id,username)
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
            UNIQUE(follower,following)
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

init_db()

def current_time():
    return datetime.now().isoformat(timespec="seconds")

def notify(receiver, sender, message):
    if receiver == sender:
        return
    with conn() as db:
        db.execute("""
        INSERT INTO notifications(receiver,sender,message,created)
        VALUES(?,?,?,?)
        """, (receiver,sender,message,current_time()))

def register(name,password):
    name=name.strip()
    if len(name)<3 or not name.replace("_","").isalnum():
        return False,"Username kamida 3 ta belgi bo‘lsin."
    if len(password)<6:
        return False,"Parol kamida 6 ta belgi bo‘lsin."

    salt=secrets.token_hex(16)
    hashed=hashlib.pbkdf2_hmac(
        "sha256",password.encode(),bytes.fromhex(salt),200000
    ).hex()

    try:
        with conn() as db:
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?)",
                (name,hashed,salt,"")
            )
        return True,"Akkaunt yaratildi!"
    except sqlite3.IntegrityError:
        return False,"Username band."

def login(name,password):
    with conn() as db:
        row=db.execute(
            "SELECT password,salt FROM users WHERE username=?",
            (name.strip(),)
        ).fetchone()

    if not row:
        return False

    hashed=hashlib.pbkdf2_hmac(
        "sha256",password.encode(),bytes.fromhex(row[1]),200000
    ).hex()

    return secrets.compare_digest(hashed,row[0])

def get_users():
    with conn() as db:
        return [x[0] for x in db.execute(
            "SELECT username FROM users ORDER BY username"
        )]

def add_post(user,text):
    with conn() as db:
        db.execute(
            "INSERT INTO posts(username,content,created) VALUES(?,?,?)",
            (user,text,current_time())
        )

def get_posts(search=""):
    with conn() as db:
        return db.execute("""
        SELECT p.id,p.username,p.content,p.created,
        (SELECT COUNT(*) FROM likes WHERE post_id=p.id)
        FROM posts p
        WHERE p.content LIKE ? OR p.username LIKE ?
        ORDER BY p.id DESC
        """,(f"%{search}%",f"%{search}%")).fetchall()

def like(pid,user):
    with conn() as db:
        exists=db.execute(
            "SELECT 1 FROM likes WHERE post_id=? AND username=?",
            (pid,user)
        ).fetchone()

        if exists:
            db.execute(
                "DELETE FROM likes WHERE post_id=? AND username=?",
                (pid,user)
            )
        else:
            db.execute(
                "INSERT OR IGNORE INTO likes VALUES(?,?)",
                (pid,user)
            )
            owner=db.execute(
                "SELECT username FROM posts WHERE id=?",(pid,)
            ).fetchone()
            if owner:
                notify(owner[0],user,"❤️ Postingizga like bosdi")

def is_liked(pid,user):
    with conn() as db:
        return db.execute(
            "SELECT 1 FROM likes WHERE post_id=? AND username=?",
            (pid,user)
        ).fetchone() is not None

def delete_post(pid,user):
    with conn() as db:
        db.execute(
            "DELETE FROM posts WHERE id=? AND username=?",
            (pid,user)
        )
        db.execute("DELETE FROM likes WHERE post_id=?",(pid,))
        db.execute("DELETE FROM comments WHERE post_id=?",(pid,))

def add_comment(pid,user,text):
    with conn() as db:
        owner=db.execute(
            "SELECT username FROM posts WHERE id=?",(pid,)
        ).fetchone()
        db.execute("""
        INSERT INTO comments(post_id,username,content,created)
        VALUES(?,?,?,?)
        """,(pid,user,text,current_time()))
    if owner:
        notify(owner[0],user,"💬 Postingizga izoh yozdi")

def get_comments(pid):
    with conn() as db:
        return db.execute(
            "SELECT username,content FROM comments WHERE post_id=? ORDER BY id DESC",
            (pid,)
        ).fetchall()

def follow(user,target):
    if user==target:
        return
    with conn() as db:
        exists=db.execute(
            "SELECT 1 FROM follows WHERE follower=? AND following=?",
            (user,target)
        ).fetchone()
        if exists:
            db.execute(
                "DELETE FROM follows WHERE follower=? AND following=?",
                (user,target)
            )
        else:
            db.execute(
                "INSERT OR IGNORE INTO follows VALUES(?,?)",
                (user,target)
            )
            notify(target,user,"➕ Sizga obuna bo‘ldi")

def following(user,target):
    with conn() as db:
        return db.execute(
            "SELECT 1 FROM follows WHERE follower=? AND following=?",
            (user,target)
        ).fetchone() is not None

def add_story(user,text):
    with conn() as db:
        db.execute(
            "INSERT INTO stories(username,content,created) VALUES(?,?,?)",
            (user,text,current_time())
        )

def get_stories():
    cutoff=(datetime.now()-timedelta(hours=24)).isoformat()
    with conn() as db:
        return db.execute(
            "SELECT username,content,created FROM stories WHERE created>? ORDER BY id DESC",
            (cutoff,)
        ).fetchall()

def send_message(sender,receiver,text):
    with conn() as db:
        db.execute(
            "INSERT INTO messages(sender,receiver,content,created) VALUES(?,?,?,?)",
            (sender,receiver,text,current_time())
        )
    notify(receiver,sender,"💬 Sizga yangi xabar")

def get_messages(a,b):
    with conn() as db:
        return db.execute("""
        SELECT sender,content,created FROM messages
        WHERE (sender=? AND receiver=?) OR (sender=? AND receiver=?)
        ORDER BY id
        """,(a,b,b,a)).fetchall()

def get_notifications(user):
    with conn() as db:
        return db.execute(
            "SELECT id,sender,message,created,seen FROM notifications WHERE receiver=? ORDER BY id DESC",
            (user,)
        ).fetchall()

def profile(user):
    with conn() as db:
        return db.execute(
            "SELECT bio FROM users WHERE username=?",(user,)
        ).fetchone()

def profile_counts(user):
    with conn() as db:
        p=db.execute("SELECT COUNT(*) FROM posts WHERE username=?",(user,)).fetchone()[0]
        f=db.execute("SELECT COUNT(*) FROM follows WHERE following=?",(user,)).fetchone()[0]
        g=db.execute("SELECT COUNT(*) FROM follows WHERE follower=?",(user,)).fetchone()[0]
    return p,f,g


# DESIGN
st.markdown("""
<style>
.stApp{background:#08090c;color:white}
section[data-testid="stSidebar"]{background:#111318}
h1,h2,h3,p,label{color:#f5f5f5}
.brand{font-size:36px;font-weight:900;letter-spacing:2px}
.stButton button{background:#20242c;color:white;border:1px solid #555;border-radius:10px}
</style>
""",unsafe_allow_html=True)


# LOGIN
if "user" not in st.session_state:
    st.session_state.user=""

if not st.session_state.user:
    st.markdown('<div class="brand">⚡ SWER SOCIAL</div>',unsafe_allow_html=True)
    st.caption("CONNECT • SHARE • DISCOVER")

    t1,t2=st.tabs(["Kirish","Ro‘yxatdan o‘tish"])

    with t1:
        with st.form("login"):
            name=st.text_input("Username")
            password=st.text_input("Parol",type="password")
            submit=st.form_submit_button("Kirish")
            if submit:
                if login(name,password):
                    st.session_state.user=name.strip()
                    st.rerun()
                else:
                    st.error("Username yoki parol noto‘g‘ri")

    with t2:
        with st.form("register"):
            name=st.text_input("Yangi username")
            password=st.text_input("Yangi parol",type="password")
            confirm=st.text_input("Parolni takrorlang",type="password")
            submit=st.form_submit_button("Akkaunt yaratish")
            if submit:
                if password!=confirm:
                    st.error("Parollar mos emas")
                else:
                    ok,msg=register(name,password)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
    st.stop()


me=st.session_state.user

with st.sidebar:
    st.markdown("## ⚡ SWER SOCIAL")
    st.write("👤 "+me)
    page=st.radio("MENYU",[
        "🏠 Bosh sahifa","⭕ Stories","🌍 Explore",
        "👤 Profil","💬 Chat","🔔 Bildirishnomalar"
    ])
    if st.button("Chiqish"):
        st.session_state.user=""
        st.rerun()


# HOME
if page=="🏠 Bosh sahifa":
    st.markdown('<div class="brand">⚡ SWER SOCIAL</div>',unsafe_allow_html=True)
    st.caption("Your social world")

    with st.form("newpost",clear_on_submit=True):
        content=st.text_area("Nima haqida yozmoqchisiz?",max_chars=2000)
        send=st.form_submit_button("🚀 Post joylash")
        if send:
            if content.strip():
                add_post(me,content.strip())
                st.rerun()
            else:
                st.warning("Post yozing")

    search=st.text_input("🔎 Qidirish")
    posts=get_posts(search)

    for p in posts:
        pid,author,text,created,likes=p
        with st.container(border=True):
            st.markdown(f"**👤 {author}**")
            st.caption(created)
            st.write(text)
            a,b,c=st.columns(3)
            with a:
                if st.button("❤️ Like" if not is_liked(pid,me) else "💔 Unlike",key=f"l{pid}"):
                    like(pid,me)
                    st.rerun()
            with b:
                st.write(f"❤️ {likes}")
            with c:
                if author==me and st.button("🗑 O‘chirish",key=f"d{pid}"):
                    delete_post(pid,me)
                    st.rerun()

            with st.expander("💬 Izohlar"):
                for cm in get_comments(pid):
                    st.write(f"**{cm[0]}:** {cm[1]}")
                with st.form(f"c{pid}"):
                    comment=st.text_input("Izoh")
                    send=st.form_submit_button("Yuborish")
                    if send and comment.strip():
                        add_comment(pid,me,comment.strip())
                        st.rerun()


# STORIES
elif page=="⭕ Stories":
    st.title("⭕ SWER STORIES")
    with st.form("story",clear_on_submit=True):
        text=st.text_area("Hikoya yozing",max_chars=500)
        send=st.form_submit_button("Story joylash")
        if send and text.strip():
            add_story(me,text.strip())
            st.rerun()

    for s in get_stories():
        with st.container(border=True):
            st.write("⭕ "+s[0])
            st.write(s[1])
            st.caption(s[2])


# EXPLORE
elif page=="🌍 Explore":
    st.title("🌍 SWER EXPLORE")
    search=st.text_input("Username qidirish")
    for user in get_users():
        if user==me or search.lower() not in user.lower():
            continue
        with st.container(border=True):
            st.subheader("👤 "+user)
            info=profile(user)
            st.write(info[0] or "Bio yo‘q")
            if st.button(
                "➖ Obunani bekor qilish" if following(me,user) else "➕ Obuna bo‘lish",
                key=f"f{user}"
            ):
                follow(me,user)
                st.rerun()


# PROFILE
elif page=="👤 Profil":
    st.title("👤 "+me)
    p,f,g=profile_counts(me)
    a,b,c=st.columns(3)
    a.metric("Postlar",p)
    b.metric("Obunachilar",f)
    c.metric("Obunalar",g)

    info=profile(me)
    with st.form("bio"):
        bio=st.text_area("Bio",value=info[0] or "")
        save=st.form_submit_button("Saqlash")
        if save:
            with conn() as db:
                db.execute("UPDATE users SET bio=? WHERE username=?",(bio,me))
            st.success("Profil saqlandi")
            st.rerun()

    st.subheader("Mening postlarim")
    for p in get_posts():
        if p[1]==me:
            st.write(p[2])


# CHAT
elif page=="💬 Chat":
    st.title("💬 SWER CHAT")
    others=[u for u in get_users() if u!=me]
    if others:
        target=st.selectbox("Suhbatdosh",others)
        for msg in get_messages(me,target):
            st.write(("Siz: " if msg[0]==me else target+": ")+msg[1])
            st.caption(msg[2])

        with st.form("chat",clear_on_submit=True):
            text=st.text_input("Xabar")
            send=st.form_submit_button("📨 Yuborish")
            if send and text.strip():
                send_message(me,target,text.strip())
                st.rerun()
    else:
        st.info("Hozircha boshqa foydalanuvchilar yo‘q")


# NOTIFICATIONS
elif page=="🔔 Bildirishnomalar":
    st.title("🔔 Bildirishnomalar")
    notifications=get_notifications(me)

    for n in notifications:
        with st.container(border=True):
            st.write("👤 "+n[1])
            st.write(n[2])
            st.caption(n[3])

    if st.button("Hammasini o‘qilgan qilish"):
        with conn() as db:
            db.execute("UPDATE notifications SET seen=1 WHERE receiver=?",(me,))
        st.rerun()


st.divider()
st.caption("⚡ SWER SOCIAL | Created by SWER")
                         
