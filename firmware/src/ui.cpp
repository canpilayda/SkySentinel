#include "ui.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Arduino.h>
#include <Wire.h>
#include "pins.h"
#include "sensors.h"
using namespace sky;

static Adafruit_SSD1306 oled(128, 64, &Wire, -1, 400000, 400000);
static bool oledOk = false, mpuOk = false, bmpOk = false;
static const char* PH[] = {"RAMPADA", "MOTORLU", "SUZULME", "INIS", "YERDE"};

void uiBegin() {
  for (int p : {PIN_LED_OK, PIN_LED_WARN, PIN_LED_ALARM, PIN_BUZZER}) pinMode(p, OUTPUT);
  sensorsPresent(mpuOk, bmpOk);
  Wire.beginTransmission(0x3C);
  if (Wire.endTransmission() == 0) oledOk = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C, true, false);
}

void uiUpdate(const Telemetry& t, bool haveKey, bool haveData) {
  bool alarm = t.flags & FL_LINK_ALARM, warn = t.flags & FL_GPS_SUSPECT;
  digitalWrite(PIN_LED_ALARM, alarm);
  digitalWrite(PIN_LED_WARN, !alarm && warn);
  digitalWrite(PIN_LED_OK, !alarm && !warn);
  bool blink = (millis() / 250) & 1;
  digitalWrite(PIN_BUZZER, blink && (alarm || (t.flags & FL_BEACON) || t.phase == PH_LANDED));
  if (!oledOk) return;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.printf("SkySentinel %s", haveKey ? "" : "ANAHTAR?");
  oled.setCursor(0, 12);
  if (!haveData) {
    oled.printf("Veri bekleniyor\nMPU:%s BMP:%s", mpuOk ? "OK" : "YOK", bmpOk ? "OK" : "YOK");
  } else {
    oled.printf("%-8s %s", t.phase < 5 ? PH[t.phase] : "?", t.flags & FL_PYRO_FIRED ? "PARASUT" : "");
    oled.setCursor(0, 24);
    oled.printf("H:%5ldm V:%4dm/s", (long)(t.kf_alt_cm / 100), t.kf_vz_cms / 100);
    oled.setCursor(0, 36);
    oled.printf("GPS:%5ldm %s", (long)(t.gps_alt_cm / 100),
                t.flags & FL_GPS_SUSPECT ? "SUPHELI" : t.flags & FL_GPS_FIX ? "OK" : "YOK");
    oled.setTextSize(2);
    oled.setCursor(0, 48);
    oled.print(alarm ? "SALDIRI" : warn ? "SUPHELI" : "NORMAL");
  }
  oled.display();
}
