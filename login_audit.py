from datetime import datetime, timezone
import hmac
import libsql
import pandas as pd
import streamlit as st

CANARY_SLOT = "canary_51"
ADMIN_SLOT = "admin"


@st.cache_resource
def get_audit_conn():
    conn = libsql.connect(
        database=st.secrets["TURSO_DATABASE_URL"],
        auth_token=st.secrets["TURSO_AUTH_TOKEN"],
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS password_login_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_label TEXT NOT NULL,
            is_honeypot INTEGER NOT NULL DEFAULT 0,
            logged_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_login_events_slot_time
        ON password_login_events (slot_label, logged_at)
    """)
    conn.commit()
    return conn


def _slot_map() -> dict[str, str]:
    """Maps secret_password -> slot_label."""
    slots = dict(st.secrets.get("access_slots", {}))
    return {str(code): str(label) for label, code in slots.items() if code}


def verify_access_code(entered_code: str) -> tuple[bool, str | None, bool, bool]:
    """Returns (is_valid, slot_label, is_honeypot, is_admin)."""
    if not entered_code:
        return False, None, False, False

    admin_pwd = str(st.secrets.get("admin_password", "") or "")
    if admin_pwd and hmac.compare_digest(entered_code, admin_pwd):
        return True, ADMIN_SLOT, False, True

    for secret_code, label in _slot_map().items():
        if hmac.compare_digest(entered_code, secret_code):
            return True, label, label == CANARY_SLOT, False

    return False, None, False, False


def record_login_event(
    slot_label: str,
    is_honeypot: bool = False,
    *,
    is_admin: bool = False,
    log_admin: bool = False,
) -> None:
    if is_admin and not log_admin:
        return
    conn = get_audit_conn()
    now_utc = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO password_login_events (slot_label, is_honeypot, logged_at)
        VALUES (?, ?, ?)
        """,
        (slot_label, 1 if is_honeypot else 0, now_utc),
    )
    conn.commit()
    st.cache_data.clear()


@st.cache_data(ttl=15)
def load_login_events(limit: int = 5000) -> pd.DataFrame:
    conn = get_audit_conn()
    cur = conn.execute(
        """
        SELECT id, slot_label, is_honeypot, logged_at
        FROM password_login_events
        ORDER BY id DESC
        LIMIT ?
        """,
        (int(limit),),
    )
    rows = cur.fetchall()
    if not rows:
        return pd.DataFrame(columns=["id", "slot_label", "is_honeypot", "logged_at"])
    df = pd.DataFrame(rows, columns=["id", "slot_label", "is_honeypot", "logged_at"])
    df["logged_at_dt"] = pd.to_datetime(df["logged_at"], utc=True, errors="coerce")
    return df


def build_slot_summary(events_df: pd.DataFrame) -> pd.DataFrame:
    all_labels = list(dict(st.secrets.get("access_slots", {})).keys())
    if events_df.empty:
        return pd.DataFrame({
            "slot_label": all_labels,
            "total_logins": 0,
            "active_days": 0,
            "max_1h_burst": 0,
            "last_seen_utc": pd.NaT,
            "is_honeypot": [lbl == CANARY_SLOT for lbl in all_labels],
        })

    rows = []
    labels = sorted(set(all_labels) | set(events_df["slot_label"].unique()))
    for label in labels:
        sub = events_df[events_df["slot_label"] == label].sort_values("logged_at_dt")
        times = sub["logged_at_dt"].dropna()
        if times.empty:
            max_burst = 0
            last_seen = pd.NaT
            active_days = 0
        else:
            counts_1h = [
                int(((times >= t) & (times < t + pd.Timedelta(hours=1))).sum())
                for t in times
            ]
            max_burst = max(counts_1h)
            last_seen = times.max()
            active_days = times.dt.date.nunique()

        rows.append({
            "slot_label": label,
            "total_logins": int(len(sub)),
            "active_days": int(active_days),
            "max_1h_burst": int(max_burst),
            "last_seen_utc": last_seen,
            "is_honeypot": label == CANARY_SLOT,
        })

    return pd.DataFrame(rows).sort_values(
        ["is_honeypot", "max_1h_burst", "total_logins"],
        ascending=[False, False, False],
    )
