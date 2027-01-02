from __future__ import annotations

import base64
import hashlib
import hmac
import html
import streamlit as st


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


def render_slot_watermark(
    slot_label: str,
    *,
    opacity: float = 0.045,
    font_size: int = 10,
) -> None:
    """Renders a denser, smaller repeating SVG watermark across the app background."""
    if not slot_label:
        return

    code = html.escape(get_watermark_code(slot_label))
    safe_opacity = max(0.015, min(0.18, float(opacity)))
    size = max(8, min(16, int(font_size)))

    # Tighter tile so complete codes show up in narrow gaps and margins.
    tile_w, tile_h = 230, 130
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="{tile_w}" height="{tile_h}" viewBox="0 0 {tile_w} {tile_h}">
      <g transform="rotate(-22 {tile_w // 2} {tile_h // 2})"
         font-family="monospace, sans-serif" font-size="{size}" font-weight="600" letter-spacing="1.5">
        <text x="8" y="42" fill="#ffffff" fill-opacity="{safe_opacity}">{code}</text>
        <text x="112" y="88" fill="#000000" fill-opacity="{safe_opacity}">{code}</text>
        <text x="18" y="124" fill="#000000" fill-opacity="{safe_opacity}">{code}</text>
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
        [data-testid="stHeader"],
        [data-testid="stMain"],
        [data-testid="stMainBlockContainer"],
        .stElementContainer,
        [data-testid="stMetric"],
        [data-testid="stExpander"] > details {{
            background-color: transparent !important;
        }}
        [data-testid="stDataFrame"],
        [data-testid="stDataFrame"] > div {{
            background: transparent !important;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


_ORIGINAL_DATAFRAME = st.dataframe


def tracked_dataframe(data, *, slot_label: str | None = None, **kwargs):
    """Renders the original st.dataframe followed by a subtle slot-keyed reference caption."""
    result = _ORIGINAL_DATAFRAME(data, **kwargs)

    active_slot = slot_label or st.session_state.get("auth_slot", "")
    if active_slot:
        code = html.escape(get_watermark_code(active_slot))
        st.markdown(
            f"""
            <div style="
                font-family: monospace, sans-serif;
                font-size: 0.68rem;
                letter-spacing: 0.06em;
                opacity: 0.28;
                text-align: right;
                margin-top: -0.45rem;
                margin-bottom: 0.75rem;
                pointer-events: none;
                user-select: none;
            ">Ref: {code}</div>
            """,
            unsafe_allow_html=True,
        )

    return result
