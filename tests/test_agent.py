"""Ajan yolu: MCP araçları -> yer istasyonu -> onay -> komut -> roket. Gerçek MCP istemcisiyle."""
import asyncio, json, os, pathlib, sys, threading, time
import pytest
from skysentinel import station as S
from skysentinel.sim import KEY

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def st():
    s = S.Station(S.load_scenario("gps_ani"), speed=6, key=KEY, pin="123456", epoch_file=None)
    srv = S.serve(s, 8799)
    threading.Thread(target=s.loop, daemon=True).start()
    yield s
    srv.shutdown()


def test_agent_flow(st):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        env = {**os.environ, "SKYSENTINEL_URL": "http://127.0.0.1:8799", "PYTHONPATH": str(ROOT)}
        async with stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "skysentinel.mcp_server"], env=env)) as (r, w):
            async with ClientSession(r, w) as c:
                await c.initialize()
                names = {t.name for t in (await c.list_tools()).tools}
                assert names == {"get_telemetry_window", "run_physics_check", "query_ml_model", "get_link_stats",
                                 "propose_action", "send_signed_command", "write_incident_report"}

                async def call(n, **a):
                    return json.loads((await c.call_tool(n, a)).content[0].text)
                for _ in range(200):
                    s = await call("get_link_stats")
                    if any(a["tur"] == "gps" for a in s["alarmlar"]):
                        break
                    await asyncio.sleep(0.05)
                assert any(a["tur"] == "gps" for a in s["alarmlar"])
                assert (await call("run_physics_check"))["kural_etiketi"] == "gps"
                assert len(await call("get_telemetry_window", seconds=3)) > 5
                assert (await call("query_ml_model"))["ml"]["etiket"] == "gps"
                assert "hata" in await call("propose_action", command="DEPLOY", reason="x")
                p = await call("propose_action", command="SAFE_ON", reason="GPS güvenilmez")
                assert "hata" in await call("send_signed_command", proposal_id=p["id"])     # onaysız gitmez
                assert "hata" in st.decide(p["id"], True, "000000")                          # yanlış PIN
                assert "hata" in await call("send_signed_command", proposal_id=p["id"])
                assert st.decide(p["id"], True, "123456")["durum"] == "onaylandı"
                assert (await call("send_signed_command", proposal_id=p["id"]))["durum"] == "gönderildi"
                assert "hata" in await call("send_signed_command", proposal_id=p["id"])     # ikinci kez gitmez
                for _ in range(100):
                    if "SAFE_MODE" in st.state()["tm"]["bayraklar"]:
                        return
                    await asyncio.sleep(0.05)
                raise AssertionError("güvenli mod roketten doğrulanmadı")
    asyncio.run(go())


def test_api_rejects_foreign_origin(st):
    import urllib.request, urllib.error
    for h in ({"Origin": "https://evil.example"}, {"Host": "evil.example"}):
        req = urllib.request.Request("http://127.0.0.1:8799/api/propose", b"{}", {"Content-Type": "application/json", **h})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req)
        assert e.value.code == 403


def test_agent_process_has_no_key():
    src = (ROOT / "skysentinel/mcp_server.py").read_text(encoding="utf-8")
    assert "load_key" not in src and "load_pin" not in src and "from ." not in src
