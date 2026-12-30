// Ayarlanabilir eşikler. Bir değeri değiştirirsen `python -m skysentinel.experiments` ile yeniden ölç.
#pragma once
#include <stdint.h>
namespace sky {
struct Config {
  // Uçuş evreleri
  float launch_acc_g = 3.0f;          // boyuna ivme bu değeri aşarsa kalkış
  int launch_samples = 5;             // art arda örnek (50 Hz'de 100 ms)
  float burnout_acc_g = 0.5f;
  float boost_max_s = 6.0f;           // motor bitişi görülmezse en geç
  float min_deploy_s = 2.0f;          // kalkıştan sonra bundan önce paraşüt açma
  int apogee_samples = 3;             // dikey hız <= 0, art arda
  float baro_drop_m = 10.0f;          // yedek ölçüt: ham barometre tepeden bu kadar düştü
  int baro_drop_samples = 10;
  float backup_timer_s = 20.0f;       // kalkıştan sonra kesin açma. KENDİ ROKETİNE GÖRE AYARLA.
  float pyro_pulse_s = 1.0f;
  float landed_window_s = 5.0f;
  // GPS denetimi (temiz uçuşlardaki normal farkın üstünde seçildi, bkz. SONUCLAR.md)
  float gps_alt_base_m = 25.0f;
  float gps_alt_per_vz = 0.30f;       // hızlıyken GPS gecikmesi irtifa farkı yaratır
  float gps_alt_per_h = 0.08f;        // barometre 15 °C varsayar; sıcak/soğuk havada irtifayla orantılı hata
  float gps_dalt_mps = 15.0f;         // 1 saniyelik irtifa değişimi farkı
  float gps_hvel_base = 12.0f;        // yatay hız farkı, m/s
  float gps_hvel_per_s = 0.8f;        // IMU sapması zamanla büyür
  float gps_hvel_max_s = 20.0f;       // bundan sonra IMU yatay hızına güvenme
  int gps_vote_n = 3;                 // son 5 ölçümün kaçı bozuksa şüpheli
  int gps_clear_n = 25;               // art arda temiz ölçüm (5 Hz'de 5 s)
  // Bağlantı güvenliği
  uint32_t cmd_max_ttl_ms = 5000;     // bundan uzun ömürlü komut kabul edilmez
  uint16_t bad_alarm_10s = 20;        // 10 s'de bu kadar geçersiz paket -> alarm
  bool lockout = false;               // true: önerideki kilit. Saldırgana yaradığı için kapalı.
  uint32_t lockout_ms = 10000;
  uint32_t telemetry_period_ms = 100;
};
}  // namespace sky
