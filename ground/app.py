"""Streamlit canlı arayüz: harita/irtifa, durum, alarm listesi, operatör onayı.

streamlit run ground/app.py
"""
from __future__ import annotations

import glob
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="SkySentinel Yer İstasyonu", layout="wide")
st.title("SkySentinel – Yer İstasyonu")

STATE_COLORS = {"NORMAL": "🟢", "SUSPECT": "🟠", "ATTACK": "🔴"}
PROPOSAL_FILE = Path("data/pending_action.json")

logs = sorted(glob.glob("data/raw/telemetry_*.csv"), key=os.path.getmtime)
if not logs:
    st.info("Henüz telemetri yok. Önce `python -m ground.receiver` çalıştır.")
    st.stop()

df = pd.read_csv(logs[-1])
pos = df[df["msg"] == "GLOBAL_POSITION_INT"].tail(500)

col1, col2 = st.columns([2, 1])
with col1:
    st.subheader("Konum")
    if not pos.empty:
        st.map(pos.rename(columns={"lat": "latitude", "lon": "longitude"})[["latitude", "longitude"]])
    st.subheader("İrtifa (GPS, göreli)")
    st.line_chart(pos.set_index("t")["rel_alt_m"])
with col2:
    state = "NORMAL"  # TODO(İP5): detector çıktısını oku
    st.metric("Durum", f"{STATE_COLORS[state]} {state}")
    st.metric("Geçersiz paket", int((df["status"] == "INVALID_TAG").sum()))
    st.metric("Replay reddi", int((df["status"] == "REPLAY").sum()))

st.subheader("Ajan önerisi – operatör onayı")
if PROPOSAL_FILE.exists():
    prop = json.loads(PROPOSAL_FILE.read_text())
    st.write(prop)
    c1, c2 = st.columns(2)
    if c1.button("✅ Onayla"):
        prop["approved"] = True
        PROPOSAL_FILE.write_text(json.dumps(prop, ensure_ascii=False, indent=2))
        st.success("Onaylandı; komut MCP sunucusu tarafından gönderilecek.")
    if c2.button("❌ Reddet"):
        prop["approved"] = False
        PROPOSAL_FILE.write_text(json.dumps(prop, ensure_ascii=False, indent=2))
        st.warning("Reddedildi.")
else:
    st.caption("Bekleyen öneri yok.")
