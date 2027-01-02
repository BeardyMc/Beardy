import hashlib
from pathlib import Path
import re
import streamlit as st
import streamlit.components.v1 as components

_TZ_RE = re.compile(r"^[A-Za-z_]+(?:/[A-Za-z0-9_+-]+){0,2}$")
_BRIDGE_DIR = Path(__file__).resolve().parent / "telemetry_bridge"
_telemetry_component = components.declare_component(
    "beardy_telemetry_bridge",
    path=str(_BRIDGE_DIR),
)


def _has_real_telemetry(t: dict) -> bool:
    return bool(t.get("device_hash")) or (
        t.get("client_tz") not in (None, "", "unknown", "invalid")
    )


def _parse_ua(ua: str) -> tuple[str, str, str]:
    u = ua.lower()
    if "ipad" in u or "tablet" in u:
        device_type = "tablet"
    elif "mobi" in u or "android" in u or "iphone" in u:
        device_type = "mobile"
    else:
        device_type = "desktop"

    if "windows" in u:
        os_family = "Windows"
    elif "android" in u:
        os_family = "Android"
    elif "iphone" in u or "ipad" in u or "ios" in u:
        os_family = "iOS"
    elif "mac os" in u or "macintosh" in u:
        os_family = "macOS"
    elif "linux" in u:
        os_family = "Linux"
    else:
        os_family = "Other"

    if "edg/" in u:
        browser = "Edge"
    elif "opr/" in u or "opera" in u:
        browser = "Opera"
    elif "chrome/" in u or "crios" in u:
        browser = "Chrome"
    elif "firefox/" in u or "fxios" in u:
        browser = "Firefox"
    elif "safari/" in u and "chrome" not in u:
        browser = "Safari"
    else:
        browser = "Other"

    return device_type, os_family, browser


def _context_fallbacks() -> tuple[str | None, str]:
    locale = None
    ua = ""
    ctx = getattr(st, "context", None)
    if ctx is not None:
        raw_locale = getattr(ctx, "locale", None)
        if raw_locale:
            locale = re.sub(r"[^A-Za-z-]", "", str(raw_locale))[:16] or None
        headers = getattr(ctx, "headers", None)
        if headers:
            ua = str(headers.get("User-Agent") or headers.get("user-agent") or "")
    return locale, ua


def _sanitize_telemetry(payload: dict | None) -> dict:
    data = payload if isinstance(payload, dict) else {}
    fallback_locale, fallback_ua = _context_fallbacks()

    tz = str(data.get("tz") or "unknown")
    if not _TZ_RE.match(tz):
        tz = "invalid"

    offset = data.get("offset")
    offset_min = (
        int(offset)
        if isinstance(offset, (int, float)) and -900 <= offset <= 900
        else None
    )

    raw_locale = data.get("locale") or fallback_locale or ""
    locale = re.sub(r"[^A-Za-z-]", "", str(raw_locale))[:16] or None

    raw_viewport = data.get("viewport")
    viewport = (
        None
        if raw_viewport in (None, "", "0x0")
        else (re.sub(r"[^0-9x]", "", str(raw_viewport))[:15] or None)
    )
    if viewport == "0x0":
        viewport = None

    ua = str(data.get("ua") or fallback_ua or "")
    device_type, os_family, browser_family = _parse_ua(ua)

    raw_dev = str(data.get("dev_id") or "")
    salt = str(st.secrets.get("TELEMETRY_SALT", ""))
    if raw_dev and raw_dev != "no_storage" and salt:
        device_hash = hashlib.sha256(f"{salt}:{raw_dev}".encode("utf-8")).hexdigest()[:16]
    else:
        device_hash = None

    return {
        "client_tz": tz,
        "tz_offset_min": offset_min,
        "locale": locale,
        "device_type": device_type,
        "os_family": os_family,
        "browser_family": browser_family,
        "viewport_bucket": viewport,
        "device_hash": device_hash,
    }



def capture_client_telemetry() -> dict:
    """Reads non-PII browser telemetry via a Streamlit component bridge."""
    cached = st.session_state.get("client_telemetry")
    if isinstance(cached, dict) and _has_real_telemetry(cached):
        return cached

    raw_value = _telemetry_component(default=None, key="beardy_telemetry_bridge")
    cleaned = _sanitize_telemetry(raw_value)
    if _has_real_telemetry(cleaned):
        st.session_state["client_telemetry"] = cleaned
    return cleaned
