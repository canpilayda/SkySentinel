# Mimari

## Sistem
```mermaid
flowchart LR
  SITL[ArduPilot SITL\n(drone + FC)] -- MAVLink UDP 14550 --> BR[bridge/sitl_bridge.py]
  BR -- "FC_MAVLINK, SENSOR_FEED\n(UART0 / RFC2217 :4000)" --> ESP[ESP32 güvenlik modülü\n(Wokwi)]
  ESP -- RADIO_TX --> BR
  BR -- "UDP 15010" --> CH[attacker/channel_sim.py\n+ saldırgan]
  CH -- "UDP 15021" --> GS[ground/receiver.py]
  GS --> UI[ground/app.py\nStreamlit]
  GS --> DET[ground/detector.py\nfizik + ML]
  DET -- alarm --> AG[Claude ajanı\nagent/mcp_server.py]
  AG -- öneri --> UI
  UI -- onay --> CMD[ground/command_sender.py]
  CMD -- "UDP 15020" --> CH
  CH -- "UDP 15011" --> BR
  BR -- RADIO_RX --> ESP
  ESP -- FC_CMD --> BR
  BR -- komut --> SITL
```
Komut oku kanal simülatörü (ve saldırgan) üzerinden geçer.

## Firmware (FreeRTOS görevleri)
| Görev | Dosya | Öncelik | Çekirdek | Periyot / tetik | Görev |
| --- | --- | --- | --- | --- | --- |
| link | `link_task.cpp` | 5 | 1 | 1 ms yoklama | UART0 çerçevelerini ayrıştırır, kuyruklara dağıtır |
| command | `command_task.cpp` | 4 | 1 | `qRadioRx` | Etiket + sayaç + kilit kontrolü, FC_CMD |
| crypto | `crypto_task.cpp` | 4 | 1 | `qPlain` | Ascon ile mühürleme, RADIO_TX, süre ölçümü |
| bridge | `bridge_task.cpp` | 3 | 1 | `qFcRx` / 100 ms | MAVLink ayırma, GPS kontrolü, telemetri paketleme |
| sensor | `sensor_task.cpp` | 3 | 0 | 50 Hz | MPU6050 / BMP180 (veya Python beslemesi) |
| monitor | `monitor_task.cpp` | 1 | 0 | 100 ms | Durum makinesi, OLED/LED/buzzer, STATUS, watchdog |

Kuyruklar: `qFcRx` (link→bridge), `qRadioRx` (link→command), `qPlain`
(bridge/monitor→crypto), `qEvents` (tümü→monitor). Paylaşılan sensör durumu
`sensorMutex` ile korunur. UART yazımı `link_send()` içinde mutex ile korunur.

TODO(İP3): her görevin en kötü durum çalışma süresi ve yığın kullanımı
(`uxTaskGetStackHighWaterMark`) ölçülüp bu tabloya eklenecek.

## Donanım (diagram.json)
| Bileşen | Wokwi parçası | Bağlantı |
| --- | --- | --- |
| ESP32 DevKit V1 | `wokwi-esp32-devkit-v1` | – |
| MPU6050 | `wokwi-mpu6050` | I2C SDA=21, SCL=22 (0x68) |
| BMP180 | `board-bmp180` | I2C (0x77) – gerçek kartta BMP280 |
| SSD1306 OLED | `board-ssd1306` | I2C (0x3C) |
| LED yeşil / sarı / kırmızı | `wokwi-led` + 220 Ω | GPIO 25 / 26 / 27 |
| Buzzer | `wokwi-buzzer` | GPIO 13 |
| GPS, LoRa | yok (Wokwi'de model yok) | UART0 üzerinden Python |
