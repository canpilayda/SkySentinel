# agent/ – Claude güvenlik ajanı (İP6)

Tek bir Claude ajanı, Claude Code üzerinden çalışır. Araçları bu klasördeki
MCP sunucusu (`mcp_server.py`) sağlar. **Multi-agent kullanılmıyor.**

## Güvenlik kuralları
- Anahtar yalnızca MCP sunucusu sürecinde (`ground/command_sender.py`) bulunur;
  ajan anahtarı hiçbir araç çıktısında görmez.
- Ajana yalnızca **sayısal/yapılandırılmış** veri verilir (serbest metin
  telemetri yok → prompt injection yüzeyi küçük).
- `send_signed_command` yalnızca `propose_action` ile oluşturulmuş ve operatörün
  Streamlit'te **Onayla** dediği öneriyi gönderir.
- Disarm ve fail-safe ayar komutları yetki listesinde yok.
- Ajan kapalıyken sistem kural + ML alarmlarıyla çalışmaya devam eder.

## Araçlar
| Araç | Açıklama |
| --- | --- |
| `get_telemetry_window` | Son N saniyenin özet telemetrisi |
| `run_physics_check` | Fizik kontrolü sonucu ve gerekçeleri |
| `query_ml_model` | ML olasılığı |
| `get_link_stats` | Kayıp/geçersiz/replay sayıları |
| `propose_action` | Operatöre öneri (LOITER, LAND, ALERT_ONLY) |
| `send_signed_command` | Onaylı öneriyi kimlik doğrulamalı komut olarak gönderir |
| `write_incident_report` | `agent/reports/` altına olay raporu yazar |

## Çalıştırma
Depo kökünde `claude` başlatıldığında `.mcp.json` sunucuyu otomatik tanır.
Otomatik tetikleme denemesi:
```bash
claude -p "$(cat agent/prompts/alarm_prompt.md)" --mcp-config .mcp.json
```

## Değerlendirme (H5)
`scenarios/` altında 20 etiketli senaryo hazırlanacak (en az birkaçında fizik
kontrolü ile ML çelişmeli). Doğru saldırı türü oranı ≥ %90 hedeflenir.
