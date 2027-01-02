import streamlit as st
import math
import numpy as np
import pandas as pd
import time
import requests
import json
from pathlib import Path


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

