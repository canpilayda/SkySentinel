"""SkySentinel MCP sunucusu – Claude güvenlik ajanının araçları.

Çalıştırma (Claude Code otomatik başlatır, bkz. .mcp.json):
    python -m agent.mcp_server
"""
from __future__ import annotations

import glob
import json
import os
import time
from pathlib import Path

import pandas as pd
try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from ground import physics_check
from ground.detector import Detector

mcp = _Server("skysentinel")

PROPOSAL_FILE = Path("data/pending_action.json")
REPORT_DIR = Path("agent/reports")
ALLOWED_ACTIONS = {"LOITER", "LAND", "ALERT_ONLY"}


def _latest_log() -> pd.DataFrame:
    logs = sorted(glob.glob("data/raw/telemetry_*.csv"), key=os.path.getmtime)
    if not logs:
        return pd.DataFrame()
    return pd.read_csv(logs[-1])


@mcp.tool()
def get_telemetry_window(seconds: float = 30.0) -> dict:
    """Son `seconds` saniyedeki konum/irtifa telemetrisinin sayısal özeti."""
    df = _latest_log()
    if df.empty:
        return {"error": "telemetri yok"}
    df = df[df["t"] >= df["t"].max() - seconds]
    pos = df[df["msg"] == "GLOBAL_POSITION_INT"]
    return {
        "samples": int(len(pos)),
        "rel_alt_m": {"min": float(pos["rel_alt_m"].min()), "max": float(pos["rel_alt_m"].max())},
        "vz_mps_mean": float(pos["vz_mps"].mean()),
        "lat_range": [float(pos["lat"].min()), float(pos["lat"].max())],
        "lon_range": [float(pos["lon"].min()), float(pos["lon"].max())],
        # TODO(İP6): baro irtifası, GPS–baro farkı zaman serisi (seyreltilmiş)
    }


@mcp.tool()
def run_physics_check(alt_diff_m: float, vz_diff_mps: float, pos_rate_mps: float,
                      loss_rate: float, invalid_count: int) -> dict:
    """Verilen pencere özellikleriyle kural tabanlı fizik kontrolünü çalıştırır."""
    r = physics_check.check(dict(alt_diff_m=alt_diff_m, vz_diff_mps=vz_diff_mps,
                                 pos_rate_mps=pos_rate_mps, loss_rate=loss_rate,
                                 invalid_count=invalid_count))
    return {"state": r.state, "reasons": r.reasons}


@mcp.tool()
def query_ml_model(alt_diff_m: float, vz_diff_mps: float, speed_diff_mps: float,
                   pos_rate_mps: float, loss_rate: float, invalid_count: int) -> dict:
    """ML modelinin GPS sahteciliği olasılığını döndürür (0–1)."""
    score = Detector().ml_score(dict(alt_diff_m=alt_diff_m, vz_diff_mps=vz_diff_mps,
                                     speed_diff_mps=speed_diff_mps, pos_rate_mps=pos_rate_mps,
                                     loss_rate=loss_rate, invalid_count=invalid_count))
    return {"spoof_probability": score, "model_loaded": score is not None}


@mcp.tool()
def get_link_stats() -> dict:
    """Son günlükteki geçerli / geçersiz etiket / replay paket sayıları."""
    df = _latest_log()
    if df.empty:
        return {"error": "telemetri yok"}
    return {
        "valid": int((df["status"] == "OK").sum()),
        "invalid_tag": int((df["status"] == "INVALID_TAG").sum()),
        "replay": int((df["status"] == "REPLAY").sum()),
        # TODO(İP6): kayıp oranı (LinkStats.snapshot) – receiver'dan paylaşılmalı
    }


@mcp.tool()
def propose_action(action: str, attack_type: str, justification: str) -> dict:
    """Operatöre eylem önerir. action: LOITER | LAND | ALERT_ONLY.
    attack_type: replay | forge | tamper | jamming | gps_spoof_step | gps_spoof_drift | none
    """
    if action not in ALLOWED_ACTIONS:
        return {"error": f"izin verilmeyen eylem: {action}"}
    prop = {"id": int(time.time()), "action": action, "attack_type": attack_type,
            "justification": justification[:500], "approved": None}
    PROPOSAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROPOSAL_FILE.write_text(json.dumps(prop, ensure_ascii=False, indent=2))
    return {"status": "operatör onayı bekleniyor", "proposal_id": prop["id"]}


@mcp.tool()
def send_signed_command(proposal_id: int) -> dict:
    """Operatörün ONAYLADIĞI öneriyi kimlik doğrulamalı komut olarak gönderir."""
    if not PROPOSAL_FILE.exists():
        return {"error": "öneri yok"}
    prop = json.loads(PROPOSAL_FILE.read_text())
    if prop.get("id") != proposal_id:
        return {"error": "öneri kimliği eşleşmiyor"}
    if prop.get("approved") is not True:
        return {"error": "operatör onayı yok – komut gönderilmedi"}
    if prop["action"] == "ALERT_ONLY":
        return {"status": "komut gerekmiyor"}
    from ground.command_sender import CommandSender  # anahtar yalnızca burada okunur
    ctr = CommandSender().send(prop["action"])
    prop["sent_counter"] = ctr
    PROPOSAL_FILE.write_text(json.dumps(prop, ensure_ascii=False, indent=2))
    return {"status": "gönderildi", "counter": ctr}


@mcp.tool()
def write_incident_report(title: str, attack_type: str, timeline: list[str],
                          evidence: list[str], action_taken: str) -> dict:
    """Olay raporunu Markdown olarak agent/reports/ altına yazar."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / f"olay_{time.strftime('%Y%m%d_%H%M%S')}.md"
    body = [f"# {title}", "", f"**Saldırı türü:** {attack_type}", "", "## Zaman çizelgesi"]
    body += [f"- {x}" for x in timeline] + ["", "## Kanıtlar"] + [f"- {x}" for x in evidence]
    body += ["", "## Yapılan işlem", action_taken, ""]
    path.write_text("\n".join(body))
    return {"path": str(path)}


if __name__ == "__main__":
    mcp.run()
