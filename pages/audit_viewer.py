import streamlit as st
from login_audit import (
    AUDIT_COLUMNS,
    CANARY_SLOT,
    build_slot_summary,
    load_login_events,
)

st.title("Officer Audit Viewer")

if "auth_slot" not in st.session_state or not st.session_state.auth_slot:
    st.warning("Please unlock the app with a clan access code first.")
    st.stop()

if not st.session_state.get("officer_unlocked", False):
    st.warning("Officer access is required to view login audit logs.")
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

# Top alert banners
canary_hits = int((events["slot_label"] == CANARY_SLOT).sum()) if not events.empty else 0
if canary_hits > 0:
    st.error(f"Canary triggered {canary_hits} time(s) — an unissued/leaked code was used.")

summary_df = build_slot_summary(events)
flagged_slots = (
    summary_df.loc[summary_df["flag_12d_3tz"], "slot_label"].tolist()
    if not summary_df.empty and "flag_12d_3tz" in summary_df.columns
    else []
)
if flagged_slots:
    st.warning(
        f"12-device / 3-timezone flag on: {', '.join(flagged_slots)}"
    )

# KPI strip
if not events.empty:
    valid_devs = events["device_hash"].dropna() if "device_hash" in events.columns else []
    valid_tzs = (
        events["client_tz"]
        .dropna()
        .loc[lambda s: ~s.isin(["unknown", "invalid", ""])]
        if "client_tz" in events.columns
        else []
    )
    k1, k2, k3, k4 = st.columns(2, wrap=False)
    k1.metric("Total Events", len(events))
    k2.metric("Distinct Devices", int(valid_devs.nunique()) if len(valid_devs) else 0)
    k1.metric("Distinct Timezones", int(valid_tzs.nunique()) if len(valid_tzs) else 0)
    k2.metric("Flagged Slots", len(flagged_slots))

st.subheader("Slot Summary")
only_flagged = st.checkbox("Show only 12d/3tz flagged slots", value=False)
summary_view = (
    summary_df[summary_df["flag_12d_3tz"]]
    if (only_flagged and not summary_df.empty and "flag_12d_3tz" in summary_df.columns)
    else summary_df
)
st.dataframe(summary_view, use_container_width=True, hide_index=True)

st.subheader("Raw Audit Events")
if events.empty:
    st.info("No audit events recorded yet.")
    st.stop()

f1, f2, f3, f4 = st.columns(4)
with f1:
    slot_options = ["All"] + sorted(events["slot_label"].dropna().unique().tolist())
    selected_slot = st.selectbox("Slot", slot_options)
with f2:
    event_options = ["All"] + sorted(events["event_type"].dropna().unique().tolist())
    selected_event = st.selectbox("Event type", event_options)
with f3:
    tz_options = ["All"] + sorted(events["client_tz"].dropna().unique().tolist())
    selected_tz = st.selectbox("Timezone", tz_options)
with f4:
    device_filter = st.text_input("Device hash contains", placeholder="e.g. a1b2c3d4")

view_df = events.copy()
if selected_slot != "All":
    view_df = view_df[view_df["slot_label"] == selected_slot]
if selected_event != "All":
    view_df = view_df[view_df["event_type"] == selected_event]
if selected_tz != "All":
    view_df = view_df[view_df["client_tz"] == selected_tz]
if device_filter.strip():
    needle = device_filter.strip().lower()
    view_df = view_df[
        view_df["device_hash"].fillna("").str.lower().str.contains(needle, regex=False)
    ]

display_cols = [
    "id",
    "logged_at",
    "slot_label",
    "event_type",
    "is_honeypot",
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
available_display_cols = [c for c in display_cols if c in view_df.columns]
st.dataframe(view_df[available_display_cols], use_container_width=True, hide_index=True)

export_cols = [c for c in AUDIT_COLUMNS if c in view_df.columns]
st.download_button(
    "Download Filtered Audit CSV",
    data=view_df[export_cols].to_csv(index=False),
    file_name="audit_events_filtered.csv",
    mime="text/csv",
)
