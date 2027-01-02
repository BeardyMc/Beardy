from datetime import datetime, timezone
import hmac
import time
import libsql
import pandas as pd
import streamlit as st

CANARY_SLOT = "canary_51"
ADMIN_SLOT = "admin"

AUDIT_COLUMNS = [
    "id",
    "slot_label",
    "is_honeypot",
    "logged_at",
    "event_type",
    "client_tz",
    "tz_offset_min",
    "locale",
    "device_type",
    "os_family",
    "browser_family",
    "viewport_bucket",
    "device_hash",
    "session_id",
    "page_name",
]


def _is_stale_stream_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "stream not found" in msg
        or "stream_expired" in msg
        or "stream error" in msg
        or "idle for too long" in msg
        or "rolled back" in msg
        or "sqlite_busy" in msg
        or "connection closed before message completed" in msg
        or "connection reset" in msg
        or "broken pipe" in msg
        or "transport" in msg
        or "timed out" in msg
        or ("hrana" in msg and ("404" in msg or "http error" in msg))
    )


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
            logged_at TEXT NOT NULL,
            event_type TEXT NOT NULL DEFAULT 'login_ok',
            client_tz TEXT,
            tz_offset_min INTEGER,
            locale TEXT,
            device_type TEXT,
            os_family TEXT,
            browser_family TEXT,
            viewport_bucket TEXT,
            device_hash TEXT,
            session_id TEXT,
            page_name TEXT
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_login_events_slot_time
        ON password_login_events (slot_label, logged_at)
    """)
    conn.commit()
    return conn


def reset_audit_conn() -> None:
    """Closes the cached Turso connection if possible and clears @st.cache_resource."""
    try:
        conn = get_audit_conn()
        close_fn = getattr(conn, "close", None)
        if callable(close_fn):
            close_fn()
    except Exception:
        pass
    finally:
        get_audit_conn.clear()


def run_with_reconnect(operation, *, max_retries: int = 2):
    """Runs operation(conn), reconnecting with short backoff on stale Hrana streams."""
    attempt = 0
    while True:
        try:
            return operation(get_audit_conn())
        except Exception as exc:
            if attempt >= max_retries or not _is_stale_stream_error(exc):
                raise
            attempt += 1
            print(
                f"Stale Turso audit stream detected (attempt {attempt}/{max_retries}), reconnecting: {exc}",
                flush=True,
            )
            reset_audit_conn()
            time.sleep(0.25 * attempt)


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
    event_type: str = "login_ok",
    telemetry: dict | None = None,
    page_name: str | None = None,
) -> None:
    if is_admin and not log_admin:
        return

    t = telemetry or {}
    now_utc = datetime.now(timezone.utc).isoformat()
    dev_prefix = (t.get("device_hash") or "nosid")[:8]
    session_id = st.session_state.setdefault(
        "anon_session_id",
        f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{dev_prefix}",
    )
    params = (
        slot_label,
        1 if is_honeypot else 0,
        now_utc,
        event_type,
        t.get("client_tz"),
        t.get("tz_offset_min"),
        t.get("locale"),
        t.get("device_type"),
        t.get("os_family"),
        t.get("browser_family"),
        t.get("viewport_bucket"),
        t.get("device_hash"),
        session_id,
        page_name,
    )

    def _write(conn):
        conn.execute(
            """
            INSERT INTO password_login_events (
                slot_label, is_honeypot, logged_at, event_type,
                client_tz, tz_offset_min, locale, device_type,
                os_family, browser_family, viewport_bucket,
                device_hash, session_id, page_name
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            params,
        )
        conn.commit()

    run_with_reconnect(_write)
    st.cache_data.clear()


@st.cache_data(ttl=15)
def load_login_events(limit: int = 5000) -> pd.DataFrame:
    cols_sql = ", ".join(AUDIT_COLUMNS)
    query = f"""
        SELECT {cols_sql}
        FROM password_login_events
        ORDER BY id DESC
        LIMIT ?
    """

    def _read(conn):
        cur = conn.execute(query, (int(limit),))
        return cur.fetchall()

    rows = run_with_reconnect(_read)
    if not rows:
        df = pd.DataFrame(columns=AUDIT_COLUMNS)
        df["logged_at_dt"] = pd.Series(dtype="datetime64[ns, UTC]")
        return df

    df = pd.DataFrame(rows, columns=AUDIT_COLUMNS)
    df["logged_at_dt"] = pd.to_datetime(df["logged_at"], utc=True, errors="coerce")
    return df


def build_slot_summary(events_df: pd.DataFrame) -> pd.DataFrame:
    all_labels = list(dict(st.secrets.get("access_slots", {})).keys())
    if events_df.empty:
        return pd.DataFrame({
            "slot_label": all_labels,
            "total_logins": 0,
            "distinct_devices": 0,
            "distinct_tzs": 0,
            "active_days": 0,
            "max_1h_burst": 0,
            "timezones": "",
            "device_mix": "",
            "flag_12d_3tz": False,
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

        valid_devs = sub["device_hash"].dropna()
        distinct_devices = int(valid_devs.nunique()) if not valid_devs.empty else 0

        valid_tzs = sub["client_tz"].dropna()
        valid_tzs = valid_tzs[~valid_tzs.isin(["unknown", "invalid", ""])]
        distinct_tzs = int(valid_tzs.nunique()) if not valid_tzs.empty else 0
        tz_list = ", ".join(sorted(valid_tzs.unique().tolist())[:5])

        dev_types = sub["device_type"].dropna()
        device_mix = ", ".join(
            f"{k} x{v}" for k, v in dev_types.value_counts().items()
        ) if not dev_types.empty else ""

        rows.append({
            "slot_label": label,
            "total_logins": int(len(sub)),
            "distinct_devices": distinct_devices,
            "distinct_tzs": distinct_tzs,
            "active_days": int(active_days),
            "max_1h_burst": int(max_burst),
            "timezones": tz_list,
            "device_mix": device_mix,
            "flag_12d_3tz": bool(distinct_devices >= 12 and distinct_tzs >= 3),
            "last_seen_utc": last_seen,
            "is_honeypot": label == CANARY_SLOT,
        })

    return pd.DataFrame(rows).sort_values(
        ["is_honeypot", "flag_12d_3tz", "distinct_devices", "distinct_tzs", "max_1h_burst", "total_logins"],
        ascending=[False, False, False, False, False, False],
    )
