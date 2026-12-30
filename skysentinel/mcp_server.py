"""Claude güvenlik ajanının MCP araçları (önerideki Tablo B.3).

Bu süreç ANAHTARI ve operatör PIN'ini bilmez; yer istasyonuna yalnızca yerel API ile ulaşır. Onay denetimi
burada değil yer istasyonundadır, yani ajan aracı doğrudan çağırsa bile onaysız komut gidemez.
Claude Code, depo kökündeki .mcp.json dosyasından kendisi başlatır.
"""
import datetime
import json
import os
import pathlib
import urllib.error
import urllib.request

try:                                      # mcp 2.x
    from mcp.server import MCPServer as _Server
except ImportError:                       # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

URL = os.environ.get("SKYSENTINEL_URL", "http://127.0.0.1:8765")
REPORTS = pathlib.Path(__file__).resolve().parents[1] / "raporlar"
mcp = _Server("skysentinel")


def _call(path, body=None):
    req = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(req, timeout=5) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())
    except OSError as e:
        return {"hata": f"yer istasyonuna ulaşılamadı ({e}). Önce: python -m skysentinel.station"}


@mcp.tool()
def get_telemetry_window(seconds: float = 5) -> str:
    """Son N saniyenin (en çok 12) doğrulanmış telemetrisini getirir: irtifa, hız, GPS, IMU, bayraklar."""
    return json.dumps(_call(f"/api/window?s={float(seconds)}"), ensure_ascii=False)


@mcp.tool()
def run_physics_check() -> str:
    """GPS, IMU ve barometrenin birbiriyle tutarlılığını şu an için hesaplar."""
    return json.dumps(_call("/api/physics"), ensure_ascii=False)


@mcp.tool()
def query_ml_model() -> str:
    """Makine öğrenmesi modelinin saldırı türü olasılıkları. Model yanılabilir; tek başına kanıt sayma."""
    s = _call("/api/state")
    return json.dumps(s if "hata" in s and s["hata"] and "ml" not in s else {"ml": s["ml"], "t": s["t"]}, ensure_ascii=False)


@mcp.tool()
def get_link_stats() -> str:
    """Paket kaybı, geçersiz etiket, replay sayıları, son alarmlar, roket olayları ve önerilerin durumu."""
    s = _call("/api/state")
    return json.dumps({k: s.get(k) for k in ("t", "hata", "baglanti", "alarmlar", "olaylar", "eylemler", "bitti")}, ensure_ascii=False)


@mcp.tool()
def propose_action(command: str, reason: str) -> str:
    """Operatöre eylem önerir; HİÇBİR ŞEY GÖNDERMEZ. command: SAFE_ON, SAFE_OFF, GPS_EXCLUDE, GPS_INCLUDE, PING,
    BEACON_ON, BEACON_OFF. Paraşüt komutu yoktur: paraşüte yalnızca roket karar verir."""
    return json.dumps(_call("/api/propose", {"komut": command, "gerekce": reason}), ensure_ascii=False)


@mcp.tool()
def send_signed_command(proposal_id: int) -> str:
    """Operatörün ekrandan PIN'iyle ONAYLADIĞI öneriyi araca gönderir. Onay yoksa reddedilir."""
    return json.dumps(_call("/api/send", {"id": proposal_id}), ensure_ascii=False)


@mcp.tool()
def write_incident_report(title: str, body_markdown: str) -> str:
    """Olay raporunu raporlar/ klasörüne yazar. Dosya adı otomatik verilir."""
    REPORTS.mkdir(exist_ok=True)
    base = datetime.datetime.now().strftime("olay_%Y%m%d_%H%M%S")
    for i in range(100):
        p = REPORTS / (f"{base}.md" if not i else f"{base}_{i}.md")
        try:
            with open(p, "x", encoding="utf-8") as f:
                f.write(f"# {title.strip()[:200]}\n\n{body_markdown[:20000]}\n")
            return json.dumps({"dosya": str(p)}, ensure_ascii=False)
        except FileExistsError:
            continue
    return json.dumps({"hata": "dosya yazılamadı"}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
