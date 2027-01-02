from __future__ import annotations

import base64
import hashlib
import hmac
import html
import streamlit as st
import streamlit.components.v1 as components


def _watermark_secret() -> str:
    salt = str(st.secrets.get("TELEMETRY_SALT", "") or "")
    if salt:
        return salt
    admin_pwd = str(st.secrets.get("admin_password", "") or "")
    return admin_pwd


def get_watermark_code(slot_label: str) -> str:
    """Deterministic short HMAC tag so raw slot names aren't exposed as plain text."""
    secret = _watermark_secret()
    if not secret:
        digest = hashlib.sha256(slot_label.encode("utf-8")).hexdigest().upper()
        return f"WM-{digest[:8]}"

    mac = hmac.new(
        secret.encode("utf-8"),
        f"beardy-wm:{slot_label}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest().upper()
    return f"WM-{mac[:8]}"


def build_watermark_lookup(slot_labels: list[str]) -> dict[str, str]:
    """Maps watermark code -> slot_label for officer-side verification."""
    lookup: dict[str, str] = {}
    for label in slot_labels:
        lookup[get_watermark_code(label)] = label
    return lookup


def render_slot_watermark(slot_label: str, *, opacity: float = 0.028) -> None:
    """Renders a discreet, repeating full-page SVG watermark background."""
    if not slot_label:
        return

    code = html.escape(get_watermark_code(slot_label))
    safe_opacity = max(0.01, min(0.15, float(opacity)))

    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="360" height="220" viewBox="0 0 360 220">
      <g transform="rotate(-24 180 110)" fill="#ffffff" fill-opacity="{safe_opacity}"
         font-family="monospace, sans-serif" font-size="14" font-weight="500" letter-spacing="3">
        <text x="20" y="90">{code}</text>
        <text x="170" y="185">{code}</text>
      </g>
    </svg>
    """.strip()

    encoded_svg = base64.b64encode(svg.encode("utf-8")).decode("ascii")

    st.markdown(
        f"""
        <style>
        [data-testid="stAppViewContainer"] {{
            background-image: url("data:image/svg+xml;base64,{encoded_svg}");
            background-repeat: repeat;
            background-attachment: fixed;
        }}
        [data-testid="stHeader"] {{
            background: transparent;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

