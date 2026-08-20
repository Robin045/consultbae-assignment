"""
Task 3 — Mini audio collection app.
Run from repo root: streamlit run app/streamlit_app.py

Two views:
  1. Submit  -- name + phone + record-in-browser OR upload a file
  2. View submissions -- every submission with a play button and its
     extracted duration / sample rate / bitrate / loudness (+ bonus
     noise-floor / SNR estimate)
"""
import os
import uuid
import streamlit as st

try:
    from audio_utils import extract_features
    from db import get_connection, find_or_create_person, save_submission, list_submissions, AUDIO_DIR
except ImportError:
    from app.audio_utils import extract_features
    from app.db import get_connection, find_or_create_person, save_submission, list_submissions, AUDIO_DIR

st.set_page_config(page_title="ConsultBae Audio Collector", page_icon="🎙️")
st.title("🎙️ Mini Audio Collection App")

tab_submit, tab_view = st.tabs(["Submit", "View Submissions"])

# ------------------------------------------------------------------
# TAB 1 — SUBMIT
# ------------------------------------------------------------------
with tab_submit:
    st.subheader("Submit a recording")
    name = st.text_input("Your name")
    phone = st.text_input("Phone number")

    mode = st.radio("Audio source", ["Record in browser", "Upload a file"], horizontal=True)

    audio_bytes = None
    suggested_ext = "wav"
    if mode == "Record in browser":
        rec = st.audio_input("Record your audio")
        if rec is not None:
            audio_bytes = rec.getvalue()
            suggested_ext = "wav"
    else:
        up = st.file_uploader("Upload audio file", type=["wav", "mp3", "ogg", "m4a", "webm"])
        if up is not None:
            audio_bytes = up.getvalue()
            suggested_ext = up.name.split(".")[-1].lower()

    if st.button("Submit", type="primary"):
        if not name.strip() or not phone.strip():
            st.error("Name and phone number are both required.")
        elif not audio_bytes:
            st.error("Record or upload an audio clip first.")
        else:
            # Save the raw audio file
            filename = f"{uuid.uuid4().hex}.{suggested_ext}"
            file_path = os.path.join(AUDIO_DIR, filename)
            with open(file_path, "wb") as f:
                f.write(audio_bytes)

            try:
                features = extract_features(file_path)
            except Exception as e:
                st.error(f"Could not read audio file: {e}")
                os.remove(file_path)
                st.stop()

            conn = get_connection()
            person_id, normalized_phone = find_or_create_person(conn, name.strip(), phone.strip())
            save_submission(conn, person_id, name.strip(), normalized_phone, file_path, features)
            conn.close()

            st.success("Submitted! Extracted properties:")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Duration", f"{features['duration_sec']} s")
            c2.metric("Sample rate", f"{features['sample_rate_hz']/1000:.1f} kHz")
            c3.metric("Bitrate", f"{features['bitrate_kbps']} kbps")
            c4.metric("Loudness", f"{features['loudness_db']} dB")
            if features["estimated_snr_db"] is not None:
                st.caption(f"Bonus estimate — noise floor: {features['noise_floor_db']} dB, "
                           f"est. SNR: {features['estimated_snr_db']} dB")

# ------------------------------------------------------------------
# TAB 2 — VIEW SUBMISSIONS
# ------------------------------------------------------------------
with tab_view:
    st.subheader("All submissions")
    conn = get_connection()
    rows = list_submissions(conn)
    conn.close()

    if not rows:
        st.info("No submissions yet — add one in the Submit tab.")
    else:
        for (sub_id, sname, sphone, path, dur, sr, br, loud, noise, snr, ts) in rows:
            with st.container(border=True):
                col_a, col_b = st.columns([1, 2])
                with col_a:
                    st.write(f"**{sname}**  ·  {sphone}")
                    st.caption(ts)
                    if os.path.exists(path):
                        st.audio(path)
                    else:
                        st.warning("Audio file missing on disk")
                with col_b:
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Duration", f"{dur} s")
                    m2.metric("Sample rate", f"{sr/1000:.1f} kHz" if sr else "—")
                    m3.metric("Bitrate", f"{br} kbps" if br else "—")
                    m4.metric("Loudness", f"{loud} dB" if loud is not None else "—")
                    if snr is not None:
                        st.caption(f"Bonus — noise floor: {noise} dB, est. SNR: {snr} dB")
