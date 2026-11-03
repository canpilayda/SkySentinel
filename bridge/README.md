# bridge/ – SITL ↔ Wokwi ↔ telsiz köprüsü (İP2)

Wokwi telsiz ve GPS modülü simüle edemediği için ESP32'nin "dış dünyası"
bu köprüde oluşturulur:

```
ArduPilot SITL ──MAVLink(UDP 14550)──► sitl_bridge.py ──FC_MAVLINK/SENSOR_FEED──► ESP32 (Wokwi)
                                           ▲    │                                    │
                         FC_CMD (doğrulanmış)    │ RADIO_TX (şifreli)                 │
                                           │    ▼                                    │
                                     kanal simülatörü (attacker/channel_sim.py) ◄────┘
```

## Sıra (önce en riskli adım!)

1. `python -m bridge.rfc2217_smoke_test` – Wokwi'deki ESP32 ile iki yönlü PING.
   Firmware'de `PING` çerçevesi yankılanır. **Bu çalışmadan diğer adımlara geçme.**
2. ArduPilot SITL'i başlat:
   `sim_vehicle.py -v ArduCopter --console --map --out=udp:127.0.0.1:14550`
3. `python -m bridge.sitl_bridge` – SITL verisini modüle besler, modülden gelen
   şifreli paketleri kanal simülatörüne, doğrulanmış komutları SITL'e iletir.

## Dosyalar

| Dosya | Görev |
| --- | --- |
| `rfc2217_smoke_test.py` | Wokwi RFC2217 bağlantı testi ve gidiş-dönüş süresi |
| `wokwi_link.py` | Seri hat + çerçeveleme sarmalayıcısı (okuma iş parçacığı) |
| `sensor_feed.py` | SITL değerlerinden IMU/barometre besleme çerçevesi üretir |
| `sitl_bridge.py` | Ana köprü döngüsü |
