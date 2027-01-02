import hashlib
import json
import re
import streamlit as st
import streamlit.components.v1 as components

_TZ_RE = re.compile(r"^[A-Za-z_]+(?:/[A-Za-z0-9_+-]+){0,2}$")


def _render_js_bridge(html: str, *, height: int = 1) -> None:
    iframe_fn = getattr(st, "iframe", None)
    if callable(iframe_fn):
        try:
            safe_height = height if isinstance(height, str) else max(1, int(height))
            iframe_fn(html, height=safe_height)
            return
        except (TypeError, ValueError):
            pass
    components.html(html, height=max(0, int(height)) if isinstance(height, int) else 0)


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


def _sanitize_telemetry(payload: dict) -> dict:
    tz = str(payload.get("tz") or "unknown")
    if not _TZ_RE.match(tz):
        tz = "invalid"

    offset = payload.get("offset")
    offset_min = (
        int(offset)
        if isinstance(offset, (int, float)) and -900 <= offset <= 900
        else None
    )

    locale = re.sub(r"[^A-Za-z-]", "", str(payload.get("locale") or ""))[:16] or None
    viewport = re.sub(r"[^0-9x]", "", str(payload.get("viewport") or ""))[:15] or None

    device_type, os_family, browser_family = _parse_ua(str(payload.get("ua") or ""))

    raw_dev = str(payload.get("dev_id") or "")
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
    """Reads non-PII browser telemetry once per session via a lightweight JS bridge."""
    cached = st.session_state.get("client_telemetry")
    if isinstance(cached, dict) and _has_real_telemetry(cached):
        return cached

    raw_param = st.query_params.get("telemetry")
    if raw_param:
        try:
            payload = json.loads(raw_param)
            cleaned = _sanitize_telemetry(payload)
            if _has_real_telemetry(cleaned):
                st.session_state["client_telemetry"] = cleaned
            params = dict(st.query_params)
            params.pop("telemetry", None)
            st.query_params.clear()
            for k, v in params.items():
                st.query_params[k] = v
            return cleaned
        except Exception:
            pass

    _render_js_bridge(
        """
        <script>
        (function() {
            const KEY = "beardy_anon_device_id";
            let devId = "";
            try {
                devId = localStorage.getItem(KEY) || "";
                if (!devId) {
                    devId = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now());
                    localStorage.setItem(KEY, devId);
                }
            } catch (e) {
                devId = "no_storage";
            }

            const intl = Intl.DateTimeFormat().resolvedOptions();
            const w = window.innerWidth || 0;
            const h = window.innerHeight || 0;
            const bucketW = Math.round(w / 100) * 100;
            const bucketH = Math.round(h / 100) * 100;

            const data = {
                dev_id: devId.slice(0, 64),
                tz: (intl.timeZone || "").slice(0, 64),
                offset: -new Date().getTimezoneOffset(),
                locale: (navigator.language || "").slice(0, 16),
                ua: (navigator.userAgent || "").slice(0, 240),
                viewport: `${bucketW}x${bucketH}`
            };

            const url = new URL(window.parent.location.href);
            if (!url.searchParams.get("telemetry")) {
                url.searchParams.set("telemetry", JSON.stringify(data));
                window.parent.location.replace(url.toString());
            }
        })();
        </script>
        """,
        height=0,
    )

    return _sanitize_telemetry({})
