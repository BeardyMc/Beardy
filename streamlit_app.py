import streamlit as st
import math
import numpy as np
import pandas as pd
import time
import requests
import json
from pathlib import Path
from login_audit import (
    CANARY_SLOT,
    build_slot_summary,
    load_login_events,
    record_login_event,
    verify_access_code,
)
from telemetry_client import capture_client_telemetry
from watermark import render_slot_watermark


# ==========================================
# PASSWORD GATE
# ========================================== 
if "auth_slot" not in st.session_state:
    st.session_state.auth_slot = None
    st.session_state.auth_is_canary = False


telemetry = capture_client_telemetry()

if not st.session_state.auth_slot:
    with st.form("clan_login_form", clear_on_submit=True):
        code = st.text_input("Enter clan access code", type="password")
        if st.form_submit_button("Unlock"):
            ok, slot, is_canary, is_admin = verify_access_code(code)
            if ok:
                st.session_state.auth_slot = slot
                st.session_state.auth_is_canary = is_canary
                st.session_state.officer_unlocked = is_admin
                effective_telemetry = st.session_state.get("client_telemetry") or telemetry
                record_login_event(
                    slot,
                    is_honeypot=is_canary,
                    is_admin=is_admin,
                    log_admin=False,
                    event_type="canary_hit" if is_canary else "login_ok",
                    telemetry=effective_telemetry,
                    page_name="login",
                )
                st.rerun()
            else:
                st.error("Invalid access code.")
    st.stop()


# ==========================================
# PAGE NAVIGATION
# ==========================================
pages = [
    st.Page(
        "pages/dps_optimiser.py", 
        title="DPS Optimiser", 
        icon="⚔️", 
        default = not st.session_state.get("officer_unlocked")),
]

if st.session_state.get("officer_unlocked"):
    pages.append(
        st.Page(
            "pages/audit_viewer.py", 
            title="Audit Viewer", 
            icon="🕵️",
            default=True
        )
    )

pg = st.navigation(pages)

pg.run()


if not st.session_state.get("officer_unlocked"):
    render_slot_watermark(st.session_state.auth_slot, opacity=0.055)

