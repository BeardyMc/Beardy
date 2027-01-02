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

# ==========================================
# PASSWORD GATE
# ========================================== 
if "auth_slot" not in st.session_state:
    st.session_state.auth_slot = None
    st.session_state.auth_is_canary = False

if not st.session_state.auth_slot:
    with st.form("clan_login_form", clear_on_submit=True):
        code = st.text_input("Enter clan access code", type="password")
        if st.form_submit_button("Unlock"):
            ok, slot, is_canary, is_admin = verify_access_code(code)
            if ok:
                st.session_state.auth_slot = slot
                st.session_state.auth_is_canary = is_canary
                st.session_state.officer_unlocked = is_admin
                record_login_event(slot, is_honeypot=is_canary)
                st.rerun()
            else:
                st.error("Invalid access code.")
    st.stop()

# ==========================================
# PAGE NAVIGATION
# ==========================================
pages = [
    st.Page("pages/dps_optimiser.py", title="DPS Optimiser", icon="⚔️", default=True),
]

if st.session_state.get("officer_unlocked"):
    pages.append(st.Page("pages/audit_viewer.py", title="Audit Viewer", icon="🕵️"))

pg = st.navigation(pages)

pg.run()

