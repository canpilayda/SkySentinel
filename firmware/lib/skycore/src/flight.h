// Uçuş mantığı: durum kestirimi, evreler, paraşüt kararı, GPS denetimi.
// Bu sınıf şifrelemeyi, telsizi ve komutları TANIMAZ; paraşüt kararı yalnızca sensörlere dayanır.
#pragma once
#include "config.h"
#include "gps.h"
#include "protocol.h"
#include "security.h"
namespace sky {

struct SensorSample {
  uint32_t t_ms;
  float acc[3];     // m/s², gövde ekseni; z = roketin burnu
  float gyro[3];    // rad/s
  float press_pa;
};
SensorSample decodeSensor(const SensorFrame& f);

struct EventSink {
  virtual ~EventSink() {}
  virtual void event(uint32_t t_ms, uint8_t ev, uint8_t arg, float alt_m) = 0;
};

class Flight {
 public:
  Flight(const Config& cfg, Store& store, EventSink& ev) : cfg_(cfg), store_(store), ev_(ev) {}
  void begin();                       // güç geldiğinde; yarım kalmış uçuşu yükler
  void step(const SensorSample& s);   // 50 Hz
  void gpsUpdate(const GpsFix& fix, uint32_t t_ms);
  void setGpsExcluded(bool x) { gpsExcluded_ = x; }
  void newFlight();                   // yalnızca rampada/yerde

  Phase phase() const { return phase_; }
  bool pyro() const { return pyroOn_; }
  bool gpsSuspect() const { return gpsSuspect_; }
  void fill(Telemetry& t) const;      // uçuş alanlarını doldurur

 private:
  struct Saved { uint32_t magic; uint8_t phase; uint8_t pyroDone; float p0; float gpsAlt0; uint32_t launchMs; };
  void setPhase(Phase p);
  void persist();
  void checkFaults(const SensorSample& s);
  void padUpdate(const SensorSample& s);
  void navUpdate(const SensorSample& s, float dt);
  void kfPredict(float az, float dt, bool imuOk);
  void kfBaro(float h);
  void tryResume(const SensorSample& s);
  void firePyro(bool backup);

  const Config& cfg_;
  Store& store_;
  EventSink& ev_;

  Phase phase_ = PH_PAD;
  uint32_t now_ = 0, last_ = 0, launchMs_ = 0, pyroMs_ = 0;
  bool started_ = false, pyroOn_ = false, pyroDone_ = false, backupUsed_ = false, resumed_ = false;
  bool resumePending_ = false;
  Saved saved_{};
  int resumeN_ = 0, resumeAir_ = 0;

  // Rampa kalibrasyonu
  int padN_ = 0;
  float p0_ = 101325, accAvg_[3] = {0, 0, 9.80665f}, gyroBias_[3] = {0, 0, 0};
  // Yönelim (gövde -> doğu/kuzey/yukarı) ve yalnızca IMU'dan yatay hız
  float q_[4] = {1, 0, 0, 0};
  float insVe_ = 0, insVn_ = 0, accNorm_ = 0, accUp_ = 0;
  // Dikey Kalman süzgeci: irtifa, hız, ivme sapması
  float x_[3] = {0, 0, 0}, P_[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 0.01f}};
  float baroAlt_ = 0, maxBaro_ = 0;
  // Arıza algılama
  bool imuFail_ = false, baroFail_ = false;
  float lastP_ = -1, lastA_[3] = {0, 0, 0}, lastG_[3] = {0, 0, 0};
  int sameP_ = 0, sameI_ = 0;
  // Evre sayaçları
  int launchN_ = 0, launchBaroN_ = 0, burnN_ = 0, apoN_ = 0, dropN_ = 0;
  uint32_t landRefMs_ = 0;
  float landRefAlt_ = 0;

  // GPS
  GpsFix gps_;
  uint32_t gpsMs_ = 0;
  bool gpsEver_ = false, gpsSuspect_ = false, gpsExcluded_ = false;
  float gpsAlt0_ = 0;
  int gpsPadN_ = 0;
  uint16_t gpsReasons_ = 0;
  uint8_t gpsHist_ = 0;
  int gpsClean_ = 0;
  struct GpsRef { uint32_t t; float gps, kf; } ref_[8];
  int refN_ = 0;
};
}  // namespace sky
