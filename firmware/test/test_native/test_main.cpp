// Bilgisayarda birim testleri:  pio test -e native
#include <string.h>
#include <unity.h>

#include "sslink.h"

using namespace sslink;

static const uint8_t KEY[16] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15};
static const uint8_t SID[8] = {'S', 'S', 'E', 'N', 'T', '1', 'N', 'L'};

extern "C" {
#include "crypto_aead.h"
}

void setUp() {}
void tearDown() {}

// NIST KAT (LWC_AEAD_KAT_128_128.txt, Count = 1): boş PT ve AD
void test_ascon_kat_count1() {
  uint8_t nonce[16], c[16];
  for (int i = 0; i < 16; ++i) nonce[i] = 0x10 + i;
  unsigned long long clen = 0;
  crypto_aead_encrypt(c, &clen, nullptr, 0, nullptr, 0, nullptr, nonce, KEY);
  const uint8_t expected[16] = {0x4F, 0x9C, 0x27, 0x82, 0x11, 0xBE, 0xC9, 0x31,
                                0x6B, 0xF6, 0x8F, 0x46, 0xEE, 0x8B, 0x2E, 0xC6};
  TEST_ASSERT_EQUAL_UINT64(16, clen);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(expected, c, 16);
}

// Python (common/secure_packet.py) ile birebir aynı paket: diller arası uyum testi
void test_seal_matches_python_vector() {
  const char* pt = "SkySentinel";
  uint8_t out[64];
  size_t n = sp_seal(KEY, SID, DIR_DOWNLINK, 1, PT_TELEMETRY,
                     reinterpret_cast<const uint8_t*>(pt), strlen(pt), out, sizeof(out));
  const uint8_t expected[] = {0x00, 0x00, 0x00, 0x01, 0x10, 0x9C, 0xB8, 0xBF, 0xD5, 0xA2,
                              0x3E, 0x1A, 0x80, 0xFF, 0xEF, 0x8A, 0xC3, 0x61, 0x3F, 0x41,
                              0x94, 0x9F, 0x15, 0x61, 0xB9, 0x5E, 0x10, 0x02, 0x95, 0x90,
                              0xDE, 0x08};
  TEST_ASSERT_EQUAL(sizeof(expected), n);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(expected, out, n);
}

void test_open_roundtrip_and_tamper() {
  uint8_t pkt[64], pt[64];
  const uint8_t msg[] = {1, 2, 3, 4, 5};
  size_t n = sp_seal(KEY, SID, DIR_UPLINK, 42, PT_COMMAND, msg, sizeof(msg), pkt, sizeof(pkt));
  uint32_t ctr; uint8_t type; size_t len;
  TEST_ASSERT_TRUE(sp_open(KEY, SID, DIR_UPLINK, pkt, n, &ctr, &type, pt, sizeof(pt), &len));
  TEST_ASSERT_EQUAL_UINT32(42, ctr);
  TEST_ASSERT_EQUAL_UINT8(PT_COMMAND, type);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(msg, pt, sizeof(msg));
  // Yanlış yön (yansıtma saldırısı) reddedilmeli
  TEST_ASSERT_FALSE(sp_open(KEY, SID, DIR_DOWNLINK, pkt, n, &ctr, &type, pt, sizeof(pt), &len));
  // Başlıkta (AD) veya gövdede tek bit değişimi reddedilmeli
  for (size_t i = 0; i < n; ++i) {
    pkt[i] ^= 0x01;
    TEST_ASSERT_FALSE(sp_open(KEY, SID, DIR_UPLINK, pkt, n, &ctr, &type, pt, sizeof(pt), &len));
    pkt[i] ^= 0x01;
  }
}

void test_replay_guard() {
  ReplayGuard g;
  TEST_ASSERT_TRUE(g.checkAndUpdate(1));
  TEST_ASSERT_TRUE(g.checkAndUpdate(5));
  TEST_ASSERT_FALSE(g.checkAndUpdate(5));
  TEST_ASSERT_FALSE(g.checkAndUpdate(3));
  TEST_ASSERT_TRUE(g.checkAndUpdate(6));
  TEST_ASSERT_EQUAL_UINT32(2, g.rejected());
}

struct MemStore : CounterStore {
  uint32_t limit = 0;
  int writes = 0;
  uint32_t loadLimit() override { return limit; }
  void saveLimit(uint32_t l) override { limit = l; ++writes; }
};

void test_counter_never_repeats_after_reset() {
  MemStore st;
  uint32_t last = 0;
  for (int boot = 0; boot < 3; ++boot) {  // her döngü bir "yeniden başlatma"
    ReservedCounter c(st);
    c.begin();
    for (int i = 0; i < 1500; ++i) {
      uint32_t v = c.next();
      TEST_ASSERT_TRUE(v > last);
      last = v;
    }
  }
  TEST_ASSERT_TRUE(st.writes < 10);  // her pakette değil, blok başına yazım
}

void test_abuse_lock() {
  AbuseLock lock(5000, 3, 30000);
  TEST_ASSERT_FALSE(lock.onInvalid(1000));
  TEST_ASSERT_FALSE(lock.onInvalid(2000));
  TEST_ASSERT_TRUE(lock.onInvalid(3000));
  TEST_ASSERT_TRUE(lock.locked(10000));
  TEST_ASSERT_FALSE(lock.locked(33001));
  // Pencere dışına düşen geçersiz paketler kilit açmamalı
  AbuseLock l2(1000, 3, 1000);
  l2.onInvalid(0); l2.onInvalid(1500); 
  TEST_ASSERT_FALSE(l2.onInvalid(3000));
}

void test_frame_roundtrip_and_crc() {
  const char* s = "123456789";
  TEST_ASSERT_EQUAL_HEX16(0x29B1, crc16_ccitt(reinterpret_cast<const uint8_t*>(s), 9));
  uint8_t buf[64];
  const uint8_t payload[] = {0xA5, 0x5A, 0x00, 0xFF};  // veri içinde SOF olsa da çalışmalı
  size_t n = frame_encode(FT_RADIO_TX, payload, sizeof(payload), buf, sizeof(buf));
  FrameParser p;
  p.feed(0x00); p.feed(0xA5);  // önde çöp
  bool got = false;
  for (size_t i = 0; i < n; ++i) got = p.feed(buf[i]);
  TEST_ASSERT_TRUE(got);
  TEST_ASSERT_EQUAL_UINT8(FT_RADIO_TX, p.type());
  TEST_ASSERT_EQUAL_HEX8_ARRAY(payload, p.payload(), sizeof(payload));
  buf[6] ^= 0xFF;  // bozuk veri -> CRC hatası
  got = false;
  for (size_t i = 0; i < n; ++i) got |= p.feed(buf[i]);
  TEST_ASSERT_FALSE(got);
  TEST_ASSERT_EQUAL_UINT32(1, p.crcErrors());
}

void test_gps_check_detects_offset() {
  GpsCheckConfig cfg;
  cfg.calib_samples = 10;
  GpsCheck g(cfg);
  for (int i = 0; i < 10; ++i) g.update(10.0f + 3.0f, 0, 10.0f, 0);  // 3 m sabit ofset öğrenilir
  for (int i = 0; i < 20; ++i) TEST_ASSERT_EQUAL(GPS_OK, g.update(13.2f, 0.1f, 10.0f, 0));
  for (int i = 0; i < 4; ++i) g.update(30.0f, 0, 10.0f, 0);
  TEST_ASSERT_EQUAL(GPS_SUSPECT, g.update(30.0f, 0, 10.0f, 0));
}

void test_mavlink_global_position_int() {
  // MAVLink2 GLOBAL_POSITION_INT, sondaki sıfırlar kırpılmış (hdg=0, vz=0 ...)
  uint8_t frame[10 + 20 + 2] = {0xFD, 20, 0, 0, 7, 1, 1, 33, 0, 0};
  int32_t rel_alt = 12345;  // mm
  uint32_t tboot = 1000;
  memcpy(frame + 10, &tboot, 4);
  memcpy(frame + 10 + 16, &rel_alt, 4);
  MavlinkSplitter sp;
  bool done = false;
  for (uint8_t b : frame) done = sp.feed(b);
  TEST_ASSERT_TRUE(done);
  TEST_ASSERT_EQUAL_UINT32(MAVLINK_MSG_ID_GLOBAL_POSITION_INT, sp.msgId());
  GlobalPositionInt g;
  decode_global_position_int(sp.payload(), sp.payloadLen(), &g);
  TEST_ASSERT_EQUAL_INT32(12345, g.relative_alt_mm);
  TEST_ASSERT_EQUAL_INT16(0, g.vz);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_ascon_kat_count1);
  RUN_TEST(test_seal_matches_python_vector);
  RUN_TEST(test_open_roundtrip_and_tamper);
  RUN_TEST(test_replay_guard);
  RUN_TEST(test_counter_never_repeats_after_reset);
  RUN_TEST(test_abuse_lock);
  RUN_TEST(test_frame_roundtrip_and_crc);
  RUN_TEST(test_gps_check_detects_offset);
  RUN_TEST(test_mavlink_global_position_int);
  return UNITY_END();
}
