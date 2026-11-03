// SkySentinel güvenlik modülü – derleme zamanı ayarları.
// Python karşılığı: config/skysentinel.toml  (iki dosyayı birlikte güncelle!)
#pragma once
#include <stdint.h>

// ---- Güvenlik katmanı (H1 için açık/kapalı iki derleme: platformio.ini) ----
#ifndef SS_SECURITY_ENABLED
#define SS_SECURITY_ENABLED 1
#endif

// ---- Pinler (diagram.json ile aynı) ----
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;
constexpr int PIN_LED_NORMAL = 25;   // yeşil
constexpr int PIN_LED_SUSPECT = 26;  // sarı
constexpr int PIN_LED_ATTACK = 27;   // kırmızı
constexpr int PIN_BUZZER = 13;

constexpr uint8_t OLED_ADDR = 0x3C;
constexpr uint32_t SERIAL_BAUD = 115200;  // Wokwi RFC2217 hattı (UART0)

// ---- Oturum ve anahtar ----
// Oturum değeri: "SSENT1NL" (config/skysentinel.toml -> session_id)
constexpr uint8_t SESSION_ID[8] = {0x53, 0x53, 0x45, 0x4E, 0x54, 0x31, 0x4E, 0x4C};

// YALNIZCA GELİŞTİRME İÇİN! NVS'de anahtar yoksa kullanılır ve uyarı loglanır.
// keys/dev_key.hex ile aynı olmalı. Final demosunda NVS yolu gösterilmeli.
constexpr uint8_t DEV_KEY[16] = {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
                                 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F};

// ---- Alarm eşikleri (İP1 / KT1'de kesinleşecek) ----
constexpr uint32_t INVALID_WINDOW_MS = 5000;
constexpr uint8_t INVALID_MAX_IN_WINDOW = 10;
constexpr uint32_t LOCKOUT_MS = 30000;
constexpr float GPS_BARO_ALT_DIFF_M = 8.0f;
constexpr float GPS_BARO_VZ_DIFF_MPS = 2.0f;

// ---- Telemetri paketleme ----
constexpr uint16_t TELEMETRY_MAX_PLAIN = 200;   // LoRa yayın süresi için sınır (İP3'te ölç)
constexpr uint32_t TELEMETRY_FLUSH_MS = 100;
constexpr uint32_t SENSOR_FEED_TIMEOUT_MS = 500; // besleme gelmezse Wokwi sensörlerine dön

// ---- FreeRTOS görevleri: öncelik (büyük = önemli) ve çekirdek ----
// Çekirdek 0: Wi-Fi/BT yığını kullanılmadığı için gösterge/izleme görevine ayrıldı.
constexpr int PRIO_LINK = 5, CORE_LINK = 1;        // seri hat RX (en hızlı)
constexpr int PRIO_COMMAND = 4, CORE_COMMAND = 1;  // komut doğrulama
constexpr int PRIO_CRYPTO = 4, CORE_CRYPTO = 1;    // telemetri şifreleme
constexpr int PRIO_BRIDGE = 3, CORE_BRIDGE = 1;    // MAVLink köprü + GPS kontrolü
constexpr int PRIO_SENSOR = 3, CORE_SENSOR = 0;    // IMU/baro okuma (50 Hz)
constexpr int PRIO_MONITOR = 1, CORE_MONITOR = 0;  // durum makinesi, OLED, LED, watchdog

constexpr uint32_t WDT_TIMEOUT_S = 5;
