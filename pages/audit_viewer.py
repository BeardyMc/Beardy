import streamlit as st
from login_audit import (
    AUDIT_COLUMNS,
    CANARY_SLOT,
    build_slot_summary,
    load_login_events,
)
from watermark import build_watermark_lookup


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
    st.error(f"Canary triggered {canary_hits} time(s) — an old code was used.")

summary_df = build_slot_summary(events)
flagged_slots = (
    summary_df.loc[summary_df["flag_3d_2tz"], "slot_label"].tolist()
    if not summary_df.empty and "flag_3d_2tz" in summary_df.columns
    else []
)
if flagged_slots:
    st.warning(
        f"3-device / 2-timezone flag on: {', '.join(flagged_slots)}"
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
    k1, k2 = st.columns(2, wrap=False)
    k1.metric("Total Events", len(events))
    k2.metric("Distinct Devices", int(valid_devs.nunique()) if len(valid_devs) else 0)
    k1.metric("Distinct Timezones", int(valid_tzs.nunique()) if len(valid_tzs) else 0)
    k2.metric("Flagged Slots", len(flagged_slots))

st.subheader("Slot Summary")
only_flagged = st.checkbox("Show only 3d/2tz flagged slots", value=False)
summary_view = (
    summary_df[summary_df["flag_3d_2tz"]]
    if (only_flagged and not summary_df.empty and "flag_3d_2tz" in summary_df.columns)
    else summary_df
)

if "total_logins" in summary_view.columns:
    summary_view = summary_view.sort_values(
        by="total_logins",
        ascending=False,
        kind="mergesort",
    )

st.dataframe(summary_view, width="stretch", hide_index=True)


slot_labels = list(dict(st.secrets.get("access_slots", {})).keys())
wm_lookup = build_watermark_lookup(slot_labels)

with st.expander("Watermark Code Lookup"):
    query = st.text_input(
        "Code from screenshot",
        placeholder="WM-9F3A1C2B",
        key="wm_lookup_query",
    ).strip().upper()

    if query:
        match = wm_lookup.get(query)
        st.session_state["wm_last_match"] = match
        if match:
            st.success(f"Matched slot: **{match}**")
        else:
            st.warning("No matching slot code found. Check `TELEMETRY_SALT` or screenshot cropping.")
    elif st.session_state.get("wm_last_match"):
        st.caption(f"Last matched slot: **{st.session_state['wm_last_match']}**")



st.subheader("Raw Audit Events")
if events.empty:
    st.info("No audit events recorded yet.")
    st.stop()


slot_options = ["All"] + sorted(events["slot_label"].dropna().unique().tolist())
selected_slot = st.selectbox("Slot", slot_options)

tz_options = ["All"] + sorted(events["client_tz"].dropna().unique().tolist())
selected_tz = st.selectbox("Timezone", tz_options)


view_df = events.copy()
if selected_slot != "All":
    view_df = view_df[view_df["slot_label"] == selected_slot]

if selected_tz != "All":
    view_df = view_df[view_df["client_tz"] == selected_tz]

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
st.dataframe(view_df[available_display_cols], width="stretch", hide_index=True)

export_cols = [c for c in AUDIT_COLUMNS if c in view_df.columns]
st.download_button(
    "Download Filtered Audit CSV",
    data=view_df[export_cols].to_csv(index=False),
    file_name="audit_events_filtered.csv",
    mime="text/csv",
)
