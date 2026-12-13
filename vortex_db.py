import sqlite3
import threading
from datetime import datetime

DB_PATH = "vortex_arena.db"
_lock = threading.Lock()


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def now_str():
    return datetime.now().strftime("%d-%m-%Y %H:%M")


def init_db():
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT 'Player',
                demo_points REAL DEFAULT 500.00,
                earned_points REAL DEFAULT 500.00,
                spent_points REAL DEFAULT 0.00,
                referrals INTEGER DEFAULT 0,
                games_played INTEGER DEFAULT 0,
                bonus_claimed INTEGER DEFAULT 0,
                last_bonus_ts INTEGER DEFAULT 0,
                linked_profile TEXT DEFAULT '',
                verified INTEGER DEFAULT 1,
                blocked INTEGER DEFAULT 0,
                locked INTEGER DEFAULT 0,
                joined_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS points_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                delta REAL,
                reason TEXT,
                created_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS game_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                game_name TEXT,
                selected_opt TEXT,
                points_used REAL,
                points_awarded REAL,
                status TEXT,
                created_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                k TEXT PRIMARY KEY,
                v TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS gift_codes (
                code TEXT PRIMARY KEY,
                points REAL,
                max_uses INTEGER,
                used_count INTEGER DEFAULT 0,
                active INTEGER DEFAULT 1
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS gift_redeemed (
                code TEXT,
                user_id INTEGER,
                PRIMARY KEY (code, user_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS admin_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER,
                action TEXT,
                created_at TEXT
            )
        """)

        defaults = {
            "force_join": "OFF",
            "channels": "[]",
            "daily_bonus_amt": "10.0",
            "refer_reward_amt": "25.0",
            "welcome_bonus_on": "ON",
            "welcome_bonus_amt": "500.0",
            "rain_bonus_on": "OFF",
            "rain_bonus_amt": "20.0",
            "captcha_on": "OFF",
            "maintenance_on": "OFF",
            "maintenance_msg": "Arena under maintenance.",
            "game_group": "",
            "group_notice": "",
            "all_games_enabled": "ON",
            "admin_pin": "2026",
        }
        for k, v in defaults.items():
            cur.execute("INSERT OR IGNORE INTO settings (k, v) VALUES (?, ?)", (k, v))

        cur.execute(
            "INSERT OR IGNORE INTO gift_codes (code, points, max_uses, used_count, active) VALUES (?, ?, ?, 0, 1)",
            ("NIGHT2026", 100.0, 50),
        )
        conn.commit()
        conn.close()


def get_setting(key, default=""):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT v FROM settings WHERE k = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row["v"] if row else default


def set_setting(key, val):
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("INSERT OR REPLACE INTO settings (k, v) VALUES (?, ?)", (key, str(val)))
        conn.commit()
        conn.close()


def log_admin(actor_id, action):
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO admin_logs (actor_id, action, created_at) VALUES (?, ?, ?)",
            (int(actor_id), str(action), now_str()),
        )
        conn.commit()
        conn.close()


def ensure_user(user_id, username="", first_name="Player"):
    uid = int(user_id)
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        row = cur.fetchone()
        if not row:
            w_on = get_setting("welcome_bonus_on", "ON") == "ON"
            w_pts = float(get_setting("welcome_bonus_amt", "500.0")) if w_on else 0.0
            cur.execute(
                """
                INSERT INTO users (user_id, username, first_name, demo_points, earned_points, joined_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uid, username or "", first_name or "Player", w_pts, w_pts, now_str()),
            )
            if w_pts > 0:
                cur.execute(
                    "INSERT INTO points_history (user_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
                    (uid, w_pts, "Welcome Demo Points", now_str()),
                )
            conn.commit()
            cur.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
            row = cur.fetchone()
        conn.close()
        return dict(row)


def adjust_points(user_id, delta, reason="Demo Adjustment"):
    uid = int(user_id)
    delta = round(float(delta), 2)
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT demo_points FROM users WHERE user_id = ?", (uid,))
        row = cur.fetchone()
        if not row:
            conn.close()
            return None
        new_pts = round(float(row["demo_points"]) + delta, 2)
        if new_pts < 0:
            conn.close()
            return None
        earned_add = delta if delta > 0 else 0.0
        spent_add = abs(delta) if delta < 0 else 0.0
        cur.execute(
            """
            UPDATE users
            SET demo_points = ?,
                earned_points = ROUND(earned_points + ?, 2),
                spent_points = ROUND(spent_points + ?, 2)
            WHERE user_id = ?
            """,
            (new_pts, earned_add, spent_add, uid),
        )
        cur.execute(
            "INSERT INTO points_history (user_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
            (uid, delta, reason, now_str()),
        )
        conn.commit()
        conn.close()
        return new_pts


def record_game_round(user_id, game_name, points_used, multiplier, won, selected_opt="Demo"):
    uid = int(user_id)
    points_used = round(float(points_used), 2)
    multiplier = round(float(multiplier), 2)
    awarded = round(points_used * multiplier, 2) if won else 0.0
    net = round(awarded - points_used, 2)
    status = "WIN" if won else "PLAYED"

    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT demo_points FROM users WHERE user_id = ?", (uid,))
        row = cur.fetchone()
        if not row or float(row["demo_points"]) < points_used:
            conn.close()
            return None
        new_pts = round(float(row["demo_points"]) + net, 2)
        earned_add = awarded if awarded > 0 else 0.0
        cur.execute(
            """
            UPDATE users
            SET demo_points = ?,
                earned_points = ROUND(earned_points + ?, 2),
                spent_points = ROUND(spent_points + ?, 2),
                games_played = games_played + 1
            WHERE user_id = ?
            """,
            (new_pts, earned_add, points_used, uid),
        )
        cur.execute(
            """
            INSERT INTO game_history (user_id, game_name, selected_opt, points_used, points_awarded, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, game_name, selected_opt, points_used, awarded, status, now_str()),
        )
        cur.execute(
            "INSERT INTO points_history (user_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
            (uid, net, f"Game: {game_name} ({status})", now_str()),
        )
        conn.commit()
        conn.close()
        return {"balance": new_pts, "payout": awarded, "status": status}


def get_game_history(user_id, limit=15):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT game_name, selected_opt, points_used, points_awarded, status, created_at
        FROM game_history WHERE user_id = ? ORDER BY id DESC LIMIT ?
        """,
        (int(user_id), limit),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_leaderboard(limit=10):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT user_id, first_name, demo_points, games_played FROM users ORDER BY demo_points DESC LIMIT ?",
        (limit,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_stats():
    conn = get_conn()
    cur = conn.cursor()
    total_users = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    total_games = cur.execute("SELECT COUNT(*) FROM game_history").fetchone()[0]
    total_pts = cur.execute("SELECT COALESCE(SUM(demo_points), 0) FROM users").fetchone()[0]
    conn.close()
    return {
        "total_users": total_users,
        "total_games": total_games,
        "total_points": round(float(total_pts), 2),
    }


def redeem_gift(user_id, code_str):
    uid = int(user_id)
    code = code_str.strip().upper()
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM gift_codes WHERE code = ? AND active = 1", (code,))
        g = cur.fetchone()
        if not g:
            conn.close()
            return False, "Invalid or inactive gift code."
        if int(g["used_count"]) >= int(g["max_uses"]):
            conn.close()
            return False, "Gift code limit reached."
        cur.execute("SELECT 1 FROM gift_redeemed WHERE code = ? AND user_id = ?", (code, uid))
        if cur.fetchone():
            conn.close()
            return False, "Already redeemed."
        pts = float(g["points"])
        cur.execute("UPDATE gift_codes SET used_count = used_count + 1 WHERE code = ?", (code,))
        cur.execute("INSERT INTO gift_redeemed (code, user_id) VALUES (?, ?)", (code, uid))
        cur.execute(
            "UPDATE users SET demo_points = ROUND(demo_points + ?, 2), earned_points = ROUND(earned_points + ?, 2) WHERE user_id = ?",
            (pts, pts, uid),
        )
        cur.execute(
            "INSERT INTO points_history (user_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
            (uid, pts, f"Gift Code: {code}", now_str()),
        )
        conn.commit()
        conn.close()
        return True, f"Redeemed {code}: +{pts:.2f} Demo Points!"
  
