import hmac
import streamlit as st
from login_audit import CANARY_SLOT, build_slot_summary, load_login_events

st.title("Officer Audit Viewer")

if "auth_slot" not in st.session_state or not st.session_state.auth_slot:
    st.warning("Please unlock the app with a clan access code first.")
    st.stop()

if "officer_unlocked" not in st.session_state:
    st.session_state.officer_unlocked = False

if not st.session_state.officer_unlocked:
    with st.form("officer_auth_form", clear_on_submit=True):
        admin_pwd = st.text_input("Officer password", type="password")
        if st.form_submit_button("Unlock Audit Viewer"):
            expected = st.secrets.get("password_admin", "")
            if expected and hmac.compare_digest(admin_pwd, expected):
                st.session_state.officer_unlocked = True
                st.rerun()
            else:
                st.error("Invalid officer password.")
    st.stop()

col_lock, col_refresh = st.columns([1, 1], wrap=False)
with col_lock:
    if st.button("Lock Officer View"):
        st.session_state.officer_unlocked = False
        st.rerun()
with col_refresh:
    if st.button("Refresh Logs"):
        st.cache_data.clear()
        st.rerun()

events = load_login_events()
canary_hits = int((events["slot_label"] == CANARY_SLOT).sum()) if not events.empty else 0
if canary_hits > 0:
    st.error(f"Canary triggered {canary_hits} time(s) — an unissued/leaked code was used.")

st.subheader("Slot Summary")
st.dataframe(build_slot_summary(events), use_container_width=True, hide_index=True)

st.subheader("Raw Login Timestamps")
slot_options = ["All"] + (sorted(events["slot_label"].unique().tolist()) if not events.empty else [])
selected_slot = st.selectbox("Filter by slot", slot_options)
view_df = events if selected_slot == "All" else events[events["slot_label"] == selected_slot]
st.dataframe(view_df[["id", "slot_label", "logged_at"]], use_container_width=True, hide_index=True)

st.download_button(
    "Download Login Events CSV",
    data=events[["id", "slot_label", "is_honeypot", "logged_at"]].to_csv(index=False),
    file_name="password_login_events.csv",
    mime="text/csv",
)
