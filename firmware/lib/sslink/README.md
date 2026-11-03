# sslink – taşınabilir güvenlik çekirdeği

Arduino'ya bağımlı OLMAYAN saf C++ kodu. Böylece hem ESP32'de hem de
bilgisayarda (`pio test -e native`) birim testiyle çalışır.

| Dosya | İçerik | Python karşılığı |
| --- | --- | --- |
| `frame.*` | Seri hat çerçevesi + CRC16 | `common/frame.py` |
| `secure_packet.*` | Ascon-AEAD128 ile paket mühürleme/açma, nonce | `common/secure_packet.py` |
| `replay_guard.h` | Sayaç tabanlı replay koruması | `common/replay.py` |
| `counter_reservation.h` | Yeniden başlatmada nonce tekrarını önleyen NVS blok rezervasyonu | – |
| `abuse_lock.*` | Kayan pencerede geçersiz paket sayacı → komut kilidi | – |
| `gps_check.*` | GPS ↔ barometre irtifa/dikey hız tutarlılığı | `ground/physics_check.py` |
| `mavlink_lite.*` | MAVLink v1/v2 çerçeve ayırıcı + GLOBAL_POSITION_INT çözümü | pymavlink |
