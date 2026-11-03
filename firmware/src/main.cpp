// SkySentinel – ESP32 güvenlik modülü
// Uçuş kontrolcüsü (UART, MAVLink 2) ile telsiz arasına takılır; telemetriyi
// Ascon-AEAD128 ile şifreler, komutları doğrular, GPS tutarlılığını denetler.
//
// Simülasyonda UART0 (Wokwi RFC2217, localhost:4000) üzerinden Python köprüsü
// hem "uçuş kontrolcüsü" hem de "telsiz" tarafını oynar (bkz. docs/03_mimari.md).
#include <Wire.h>
#include <esp_task_wdt.h>

#include "app.h"
#include "key_store.h"

QueueHandle_t qFcRx, qRadioRx, qPlain, qEvents;
SemaphoreHandle_t sensorMutex;
SensorState gSensor;
volatile SystemState gState = ST_NORMAL;
uint8_t gKey[16];

static void start(TaskFunction_t fn, const char* name, uint32_t stack, int prio, int core) {
  BaseType_t ok = xTaskCreatePinnedToCore(fn, name, stack, nullptr, prio, nullptr, core);
  if (ok != pdPASS) slog("HATA: %s görevi başlatılamadı", name);
}

void setup() {
  Serial.setRxBufferSize(4096);
  Serial.begin(SERIAL_BAUD);
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);

  qFcRx = xQueueCreate(16, sizeof(RawMsg));
  qRadioRx = xQueueCreate(8, sizeof(RawMsg));
  qPlain = xQueueCreate(8, sizeof(PlainPkt));
  qEvents = xQueueCreate(32, sizeof(Event));
  sensorMutex = xSemaphoreCreateMutex();

  bool from_nvs = key_store::load_key(gKey);

  // Görev watchdog'u: takılan görev -> reset. Reset sonrası davranış:
  // sayaçlar NVS'den devam eder, durum NORMAL'den başlar, FC'nin kendi
  // fail-safe'i modülden bağımsızdır (H6). docs/02_protokol.md §Watchdog
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  esp_task_wdt_config_t wdt = {.timeout_ms = WDT_TIMEOUT_S * 1000, .idle_core_mask = 0,
                               .trigger_panic = true};
  esp_task_wdt_reconfigure(&wdt);
#else
  esp_task_wdt_init(WDT_TIMEOUT_S, true);
#endif

  start(link_task, "link", 4096, PRIO_LINK, CORE_LINK);
  start(command_task, "command", 6144, PRIO_COMMAND, CORE_COMMAND);
  start(crypto_task, "crypto", 6144, PRIO_CRYPTO, CORE_CRYPTO);
  start(bridge_task, "bridge", 6144, PRIO_BRIDGE, CORE_BRIDGE);
  start(sensor_task, "sensor", 4096, PRIO_SENSOR, CORE_SENSOR);
  start(monitor_task, "monitor", 4096, PRIO_MONITOR, CORE_MONITOR);

  slog("SkySentinel basladi. Guvenlik=%d, anahtar=%s", SS_SECURITY_ENABLED,
       from_nvs ? "NVS" : "DEV_KEY (UYARI: gelistirme anahtari)");
}

void loop() {
  // Tüm iş FreeRTOS görevlerinde; Arduino loop görevi silinir.
  vTaskDelete(nullptr);
}
