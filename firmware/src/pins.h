#pragma once
// ESP32 DevKit V1 pinleri. diagram.json ile aynı olmalı.
constexpr int PIN_SDA = 21, PIN_SCL = 22;        // MPU6050, BMP180, OLED
constexpr int PIN_LED_OK = 25, PIN_LED_WARN = 26, PIN_LED_ALARM = 27;
constexpr int PIN_BUZZER = 14;
constexpr int PIN_PYRO = 13;                     // MOSFET kapısı; simülasyonda LED
constexpr int PIN_GPS_RX = 32, PIN_GPS_TX = 33;  // UART1
constexpr int PIN_LORA_RX = 16, PIN_LORA_TX = 17;  // UART2
