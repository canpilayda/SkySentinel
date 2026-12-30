// SkySentinel uçuş bilgisayarı - ESP32 giriş noktası.
//
//  Çekirdek 1: flightTask  sensör -> evre -> PARAŞÜT. Hiçbir zaman beklemez/bloklanmaz.
//  Çekirdek 0: linkTask    Ascon, komut denetimi, telemetri.   txTask: seri yazma.   uiTask: OLED, LED, buzzer.
//  linkTask çökse ya da takılsa bile flightTask çalışmayı sürdürür.
#include <Arduino.h>
#include <Preferences.h>
#include <Wire.h>
#include <driver/uart.h>
#include <mbedtls/gcm.h>
#include "app.h"
#include "pins.h"
#include "sensors.h"
#include "ui.h"
using namespace sky;

static Config cfg;

// ---- Kalıcı bellek (NVS)
struct NvsStore : Store {
  Preferences p;
  SemaphoreHandle_t m = xSemaphoreCreateMutex();
  void begin() { p.begin("sky", false); }
  bool save(const char* k, const void* d, size_t n) override {
    xSemaphoreTake(m, portMAX_DELAY);
    bool ok = p.putBytes(k, d, n) == n;
    xSemaphoreGive(m);
    return ok;
  }
  bool load(const char* k, void* d, size_t n) override {
    xSemaphoreTake(m, portMAX_DELAY);
    bool ok = p.isKey(k) && p.getBytesLength(k) == n && p.getBytes(k, d, n) == n;
    xSemaphoreGive(m);
    return ok;
  }
};
static NvsStore nvs;

// Uçuş çekirdeği flash'a kendisi yazmaz: yazma isteği kuyruğa girer, link çekirdeği yazar.
struct SaveReq { char key[8]; uint8_t n; uint8_t d[24]; };
static QueueHandle_t saveQ;
struct DeferredStore : Store {
  bool save(const char* k, const void* d, size_t n) override {
    SaveReq r{};
    if (n > sizeof r.d) return false;
    strlcpy(r.key, k, sizeof r.key);
    r.n = n;
    memcpy(r.d, d, n);
    return xQueueSend(saveQ, &r, 0) == pdTRUE;
  }
  bool load(const char* k, void* d, size_t n) override { return nvs.load(k, d, n); }
};
static DeferredStore flightStore;

// ---- Seri port. Arduino'nun Serial nesnesi okuma ve yazmada AYNI kilidi kullanır: telsiz yazması
// takılırsa uçuş görevi de Serial.available() içinde beklerdi. Bu yüzden ESP-IDF sürücüsünü doğrudan
// kullanıyor ve bütün yazmaları tek bir göreve (txTask) bırakıyoruz. Önceliği linkTask'tan yüksek: şifreleme görevi
// sonsuz döngüye girse bile uçuş olayları dışarı çıkar.
static size_t uartRead(uart_port_t u, uint8_t* b, size_t cap) {
  size_t n = 0;
  uart_get_buffered_data_len(u, &n);
  if (!n) return 0;
  int r = uart_read_bytes(u, b, n < cap ? n : cap, 0);
  return r > 0 ? r : 0;
}

struct TxFrame { uint8_t port, n; uint8_t d[FRAME_MAX + 5]; };
static QueueHandle_t txQ;
struct UartOut : FrameOut {
  uint8_t port;
  explicit UartOut(uint8_t p) : port(p) {}
  void frame(uint8_t t, const void* d, size_t n) override {
    TxFrame f;
    f.port = port;
    f.n = frameEncode(t, d, n, f.d, sizeof f.d);
    if (f.n) xQueueSend(txQ, &f, 0);  // kuyruk doluysa çerçeve atılır, görev beklemez
  }
};
static void txTask(void*) {
  TxFrame f;
  for (;;)
    if (xQueueReceive(txQ, &f, portMAX_DELAY)) uart_write_bytes((uart_port_t)f.port, (const char*)f.d, f.n);
}
static UartOut usbOut(UART_NUM_0);
#if SKY_HIL
static FrameOut& radioOut = usbOut;  // Wokwi tek seri port açar: her şey aynı hatta
#else
static HardwareSerial GpsUart(1), LoraUart(2);
struct RadioOut : UartOut {          // telemetri telsize, olaylar yalnızca USB'ye
  using UartOut::UartOut;
  void frame(uint8_t t, const void* d, size_t n) override {
    if (t == FT_TELEMETRY) UartOut::frame(t, d, n);
    usbOut.frame(t, d, n);
  }
};
static RadioOut radioOutObj(UART_NUM_2);
static FrameOut& radioOut = radioOutObj;
#endif

static uint32_t usNow() { return micros(); }
static FlightSide flightSide(cfg, flightStore, usbOut);
static LinkSide linkSide(cfg, nvs, radioOut, usNow);

struct RawFrame { uint8_t type, n; uint8_t d[CMD_PACKET_LEN + 8]; };
static QueueHandle_t rxQ;      // uçuş -> bağlantı: komut ve anahtar çerçeveleri
static QueueHandle_t snapQ;    // son telemetri (1 elemanlı, üstüne yazılır)
static volatile bool gpsExcluded = false;
static volatile uint16_t loopMaxUs = 0;
static volatile bool haveData = false;

static void toLink(uint8_t type, const uint8_t* d, size_t n) {
  RawFrame r;
  r.type = type;
  r.n = n > sizeof r.d ? sizeof r.d : n;  // fazla uzun paket zaten uzunluktan reddedilecek
  memcpy(r.d, d, r.n);
  xQueueSend(rxQ, &r, 0);
}

static void publish() {
  Telemetry t{};
  flightSide.flight.fill(t);
  xQueueOverwrite(snapQ, &t);
  digitalWrite(PIN_PYRO, flightSide.flight.pyro());
  flightSide.flight.setGpsExcluded(gpsExcluded);
  haveData = true;
}

// Kablodan gelen çerçeveler
static void onCable(FrameParser& p) {
  uint8_t t = p.type();
  if (t == FT_KEY || t == FT_BENCH) toLink(t, p.data(), p.size());
  else if (t == FT_NEW_FLIGHT) flightSide.onFrame(t, p.data(), p.size());
#if SKY_HIL
  else if (t == FT_COMMAND) toLink(t, p.data(), p.size());
  else if (t == FT_RESTART) ESP.restart();
  else if (flightSide.onFrame(t, p.data(), p.size())) publish();
#endif
}

static void flightTask(void*) {
  static FrameParser cable;
#if !SKY_HIL
  static FrameParser radio;
  static char nmea[100];
  size_t nl = 0;
#endif
  uint8_t buf[256];
  TickType_t wake = xTaskGetTickCount();
  uint32_t windowStart = millis(), worst = 0;
  for (;;) {
    uint32_t t0 = micros();
    size_t n;
    while ((n = uartRead(UART_NUM_0, buf, sizeof buf)) > 0) {
      for (size_t i = 0; i < n; i++)
        if (cable.push(buf[i])) onCable(cable);
      if (micros() - t0 > 10000) break;  // sel hâlinde bile döngüyü serbest bırak
    }
#if SKY_HIL
    const int period = 2;   // veri seri hattan geldikçe işle
#else
    const int period = 20;  // 50 Hz
    while (micros() - t0 < 5000 && (n = uartRead(UART_NUM_2, buf, sizeof buf)) > 0)
      for (size_t i = 0; i < n; i++)
        if (radio.push(buf[i]) && radio.type() == FT_COMMAND)  // telsizden yalnızca komut kabul edilir
          toLink(FT_COMMAND, radio.data(), radio.size());
    while ((n = uartRead(UART_NUM_1, buf, sizeof buf)) > 0)
      for (size_t i = 0; i < n; i++) {
        char c = buf[i];
        if (c == '$') nl = 0;
        if (nl < sizeof nmea) nmea[nl++] = c;
        if (c == '\n') { flightSide.onFrame(FT_GPS, (uint8_t*)nmea, nl); nl = 0; }
      }
    SensorFrame f{};
    static SensorFrame last{};
    f = last;
    sensorsRead(f);
    last = f;
    if (flightSide.onFrame(FT_SENSOR, (uint8_t*)&f, sizeof f)) publish();
#endif
    uint32_t dt = micros() - t0;
    if (dt > worst) worst = dt;
    if (millis() - windowStart > 1000) {
      loopMaxUs = worst > 65535 ? 65535 : worst;
      worst = 0;
      windowStart = millis();
    }
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(period));
  }
}

// H1 ölçümü: 60 baytlık telemetri için Ascon ve donanım hızlandırıcılı AES-128-GCM, 200 tekrar.
static void bench() {
  static uint8_t pt[60], ct[76], back[60], key[16] = {1}, ad[7];
  uint8_t nonce[16] = {0};
  const int N = 200;
  uint32_t t0 = micros();
  for (int i = 0; i < N; i++) { nonce[0] = i; aeadEncrypt(key, nonce, ad, 7, pt, 60, ct); }
  uint32_t t1 = micros();
  bool ok = true;
  for (int i = 0; i < N; i++) ok &= aeadDecrypt(key, nonce, ad, 7, ct, 76, back);
  uint32_t t2 = micros();
  mbedtls_gcm_context g;
  mbedtls_gcm_init(&g);
  mbedtls_gcm_setkey(&g, MBEDTLS_CIPHER_ID_AES, key, 128);
  uint8_t tag[16];
  uint32_t t3 = micros();
  for (int i = 0; i < N; i++) {
    nonce[0] = i;
    mbedtls_gcm_crypt_and_tag(&g, MBEDTLS_GCM_ENCRYPT, 60, nonce, 12, ad, 7, pt, ct, 16, tag);
  }
  uint32_t t4 = micros();
  mbedtls_gcm_free(&g);
  char s[160];
  int n = snprintf(s, sizeof s, "BENCH ascon_enc_us=%.1f ascon_dec_us=%.1f aesgcm_enc_us=%.1f ok=%d heap=%u stack=%u",
                   (t1 - t0) / (float)N, (t2 - t1) / (float)N, (t4 - t3) / (float)N, ok,
                   (unsigned)ESP.getFreeHeap(), (unsigned)uxTaskGetStackHighWaterMark(nullptr));
  usbOut.frame(FT_LOG, s, n);
}

static void linkTask(void*) {
  linkSide.link.begin();
  EventBody b{0, EV_BOOT, (uint8_t)linkSide.link.ready(), 0};
  usbOut.frame(FT_EVENT, &b, sizeof b);
  Telemetry snap{};
  for (;;) {
    xQueuePeek(snapQ, &snap, 0);
    SaveReq s;
    while (xQueueReceive(saveQ, &s, 0)) nvs.save(s.key, s.d, s.n);
    RawFrame r;
    for (int i = 0; i < 16 && xQueueReceive(rxQ, &r, 0); i++) {
      if (r.type == FT_BENCH) bench();
      else linkSide.onFrame(r.type, r.d, r.n, snap);
    }
    gpsExcluded = linkSide.gpsExcluded();
    if (haveData) linkSide.tick(snap, loopMaxUs);
#ifdef SKY_TEST_LINK_HANG
    if (snap.t_ms > SKY_TEST_LINK_HANG) for (;;) {}  // H6 testi: şifreleme görevi sonsuza dek takılıyor
#endif
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

static void uiTask(void*) {
  uiBegin();
  for (;;) {
    Telemetry t{};
    xQueuePeek(snapQ, &t, 0);
    // Uyarı bayraklarının bağlantı tarafı ayrı çekirdekte; burada yalnızca göstergedir.
    const LinkStats& s = linkSide.link.stats();
    if (s.alarm) t.flags |= FL_LINK_ALARM;
    if (linkSide.beacon()) t.flags |= FL_BEACON;
    uiUpdate(t, linkSide.link.ready(), haveData);
    vTaskDelay(pdMS_TO_TICKS(200));
  }
}

void setup() {
  pinMode(PIN_PYRO, OUTPUT);
  digitalWrite(PIN_PYRO, LOW);  // ilk iş: ateşleme çıkışı kapalı
  Serial.setRxBufferSize(4096);
  Serial.setTxBufferSize(4096);
  Serial.begin(115200);
  Serial.setRxFIFOFull(32);  // 128 baytlık donanım FIFO'su dolmadan kesme gelsin
  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  Wire.setTimeOut(20);
  nvs.begin();
  rxQ = xQueueCreate(32, sizeof(RawFrame));
  snapQ = xQueueCreate(1, sizeof(Telemetry));
  txQ = xQueueCreate(24, sizeof(TxFrame));
  saveQ = xQueueCreate(8, sizeof(SaveReq));
#if !SKY_HIL
  GpsUart.begin(9600, SERIAL_8N1, PIN_GPS_RX, PIN_GPS_TX);
  LoraUart.setTxBufferSize(1024);
  LoraUart.begin(115200, SERIAL_8N1, PIN_LORA_RX, PIN_LORA_TX);
  sensorsBegin();
#endif
  flightSide.flight.begin();
  disableCore0WDT();
  xTaskCreatePinnedToCore(flightTask, "flight", 8192, nullptr, 10, nullptr, 1);
  xTaskCreatePinnedToCore(linkTask, "link", 8192, nullptr, 5, nullptr, 0);
  xTaskCreatePinnedToCore(txTask, "tx", 3072, nullptr, 6, nullptr, 0);
  xTaskCreatePinnedToCore(uiTask, "ui", 4096, nullptr, 1, nullptr, 0);
}

void loop() { vTaskDelete(nullptr); }
