// SkySentinel ortak protokol tanımları. Python karşılığı: skysentinel/protocol.py
// İki dosya birlikte değişmeli; tests/test_protocol.py ikisini karşılaştırır.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace sky {

// ---- Seri hat çerçevesi: | 0xAA | tür | uzunluk | veri | CRC16 (2 B, LE) |
constexpr uint8_t FRAME_SYNC = 0xAA;
constexpr size_t FRAME_MAX = 200;

enum FrameType : uint8_t {
  FT_SENSOR = 0x01,      // PC -> araç: IMU + barometre
  FT_GPS = 0x02,         // PC -> araç: NMEA cümlesi
  FT_TELEMETRY = 0x10,   // araç -> yer: şifreli
  FT_COMMAND = 0x20,     // yer -> araç: şifreli
  FT_LOG = 0x30,         // araç -> PC: metin (hata ayıklama)
  FT_EVENT = 0x31,       // araç -> PC: uçuş olayı (test için, telsize çıkmaz)
  FT_KEY = 0x40,         // PC -> araç: anahtar yükleme (yalnızca kablo + rampada)
  FT_BENCH = 0x41,       // PC -> araç: şifreleme süre ölçümü
  FT_RESTART = 0x42,     // PC -> araç: yeniden başlat (test)
  FT_NEW_FLIGHT = 0x43,  // PC -> araç: kayıtlı uçuş durumunu sil
};

enum Phase : uint8_t { PH_PAD = 0, PH_BOOST, PH_COAST, PH_DESCENT, PH_LANDED };

enum Flag : uint16_t {
  FL_GPS_FIX = 1 << 0,
  FL_GPS_SUSPECT = 1 << 1,
  FL_SUS_ALT = 1 << 2,
  FL_SUS_VZ = 1 << 3,
  FL_SUS_HVEL = 1 << 4,
  FL_SAFE_MODE = 1 << 5,
  FL_GPS_EXCLUDED = 1 << 6,
  FL_NAV_GPS = 1 << 7,
  FL_LINK_ALARM = 1 << 8,
  FL_IMU_FAIL = 1 << 9,
  FL_BARO_FAIL = 1 << 10,
  FL_PYRO_FIRED = 1 << 11,
  FL_PYRO_ACTIVE = 1 << 12,
  FL_BACKUP_TIMER = 1 << 13,
  FL_RESUMED = 1 << 14,
  FL_BEACON = 1 << 15,
};

// Paraşütü açan veya engelleyen bir komut BİLEREK tanımlanmadı.
enum Command : uint8_t {
  CMD_PING = 1,
  CMD_SAFE_ON = 2,
  CMD_SAFE_OFF = 3,
  CMD_GPS_EXCLUDE = 4,
  CMD_GPS_INCLUDE = 5,
  CMD_BEACON_ON = 6,
  CMD_BEACON_OFF = 7,
};

enum CmdResult : uint8_t {
  CR_NONE = 0, CR_OK, CR_BAD_FORMAT, CR_BAD_TAG, CR_REPLAY, CR_EXPIRED,
  CR_WRONG_BOOT, CR_UNKNOWN, CR_SAFE_BLOCKED, CR_LOCKED, CR_NO_KEY,
};

enum Event : uint8_t {
  EV_BOOT = 1, EV_PHASE, EV_PYRO_ON, EV_PYRO_OFF, EV_GPS_SUSPECT, EV_GPS_OK,
  EV_KEY_LOADED, EV_CMD, EV_LINK_ALARM, EV_RESUMED, EV_BENCH,
};

#pragma pack(push, 1)
struct SensorFrame {      // 22 bayt
  uint32_t t_ms;
  int16_t acc[3];         // MPU6050 ham, ±16 g: 2048 LSB/g
  int16_t gyro[3];        // MPU6050 ham, ±1000 °/s: 32.8 LSB/(°/s)
  uint32_t press_pa;
  int16_t temp_cc;        // 0,01 °C
};

struct Telemetry {        // 60 bayt, şifrelenen kısım
  uint32_t t_ms;
  uint8_t phase;
  uint16_t flags;
  int32_t baro_alt_cm;    // rampaya göre
  int32_t kf_alt_cm;
  int16_t kf_vz_cms;
  uint16_t acc_norm_cms2;
  int16_t ins_ve_cms;     // yalnızca IMU'dan yatay hız
  int16_t ins_vn_cms;
  int32_t gps_lat_e7;
  int32_t gps_lon_e7;
  int32_t gps_alt_cm;     // rampaya göre
  uint16_t gps_speed_cms;
  uint16_t gps_course_cdeg;
  uint8_t gps_sats;
  uint8_t gps_age_ds;     // son geçerli GPS'in yaşı, 0,1 s
  uint16_t rx_ok;
  uint16_t rx_bad;        // biçim veya etiket hatası
  uint16_t rx_replay;
  uint16_t rx_expired;    // süresi geçmiş ya da başka açılışa ait
  uint16_t rx_bad_10s;    // son 10 saniyedeki geçersiz paket
  uint32_t last_cmd_ctr;
  uint8_t last_cmd_result;
  uint16_t loop_max_us;
  uint16_t crypto_us;
};

struct CommandBody {      // 9 bayt, şifrelenen kısım
  uint8_t cmd;
  uint16_t target_epoch;  // komut yalnızca bu açılış için geçerli
  uint32_t expires_ms;    // araç saatine göre son kullanma anı
  uint16_t arg;
};

struct EventBody {        // 10 bayt
  uint32_t t_ms;
  uint8_t event;
  uint8_t arg;
  int32_t alt_cm;
};

// Şifreli paket başlığı: açık gider ama Ascon'un ek verisidir (değişirse etiket tutmaz).
struct SecureHeader {     // 7 bayt
  uint8_t type;
  uint16_t epoch;
  uint32_t counter;
};
#pragma pack(pop)

static_assert(sizeof(SensorFrame) == 22, "SensorFrame");
static_assert(sizeof(Telemetry) == 60, "Telemetry");
static_assert(sizeof(CommandBody) == 9, "CommandBody");
static_assert(sizeof(EventBody) == 10, "EventBody");
static_assert(sizeof(SecureHeader) == 7, "SecureHeader");

constexpr size_t TAG_LEN = 16;
constexpr size_t KEY_LEN = 16;
constexpr size_t TM_PACKET_LEN = sizeof(SecureHeader) + sizeof(Telemetry) + TAG_LEN;     // 83
constexpr size_t CMD_PACKET_LEN = sizeof(SecureHeader) + sizeof(CommandBody) + TAG_LEN;  // 32

}  // namespace sky
