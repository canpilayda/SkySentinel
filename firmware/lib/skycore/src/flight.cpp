#include "flight.h"
#include <math.h>
#include <string.h>
namespace sky {
static constexpr float G = 9.80665f;
static constexpr uint32_t MAGIC = 0x534B5932;  // "SKY2"

SensorSample decodeSensor(const SensorFrame& f) {
  SensorSample s;
  s.t_ms = f.t_ms;
  for (int i = 0; i < 3; i++) {
    s.acc[i] = f.acc[i] * (G / 2048.0f);
    s.gyro[i] = f.gyro[i] * (0.01745329252f / 32.8f);
  }
  s.press_pa = (float)f.press_pa;
  return s;
}

static float pressureAlt(float p, float p0) { return 44330.0f * (1.0f - powf(p / p0, 0.1903f)); }

// ---------------------------------------------------------------- kalıcı durum
void Flight::persist() {
  Saved s{MAGIC, (uint8_t)phase_, (uint8_t)pyroDone_, p0_, gpsAlt0_, launchMs_};
  store_.save("flight", &s, sizeof s);
}

void Flight::begin() {
  Saved s;
  if (store_.load("flight", &s, sizeof s) && s.magic == MAGIC && s.phase >= PH_BOOST && s.phase <= PH_DESCENT) {
    saved_ = s;
    resumePending_ = true;
  }
}

void Flight::newFlight() {
  if (phase_ != PH_PAD && phase_ != PH_LANDED) return;
  phase_ = PH_PAD;
  pyroDone_ = pyroOn_ = backupUsed_ = resumed_ = resumePending_ = false;
  padN_ = 0;
  gpsPadN_ = 0;
  gpsHist_ = 0;
  gpsSuspect_ = false;
  refN_ = 0;
  launchN_ = launchBaroN_ = burnN_ = apoN_ = dropN_ = 0;
  maxBaro_ = 0;
  persist();
}

// Uçuşta güç kesilip geri geldiyse kaldığı yerden devam et. Kayıt eski olabilir (roket rampada
// yeni takılmış olabilir): yerde duran bir araçta ivme tam 1 g'dir ve dönüş yoktur. Hareketsizse
// kayıt atılır, yoksa rampada paraşüt patlatılırdı.
void Flight::tryResume(const SensorSample& s) {
  float gn = sqrtf(s.gyro[0] * s.gyro[0] + s.gyro[1] * s.gyro[1] + s.gyro[2] * s.gyro[2]);
  bool moving = fabsf(accNorm_ - G) > 1.0f || gn > 0.15f;
  bool high = pressureAlt(s.press_pa, saved_.p0) > 30.0f;
  resumeN_++;
  if (moving && high) resumeAir_++;
  if (resumeN_ < 10) return;
  resumePending_ = false;
  if (resumeAir_ < 6) {
    persist();  // PH_PAD yazar: eski kayıt silinir
    return;
  }
  p0_ = saved_.p0;
  gpsAlt0_ = saved_.gpsAlt0;
  gpsPadN_ = 1;
  pyroDone_ = saved_.pyroDone;
  // Saat de sıfırlanmış olabilir: kalkış anı ileride görünüyorsa yedek sayacı şimdiden başlat.
  launchMs_ = (saved_.launchMs <= now_ && now_ - saved_.launchMs < 120000) ? saved_.launchMs : now_;
  x_[0] = pressureAlt(s.press_pa, p0_);
  x_[1] = 0;
  x_[2] = 0;
  memset(P_, 0, sizeof P_);
  P_[0][0] = 4;
  P_[1][1] = 150 * 150;  // hız bilinmiyor: ilk barometre ölçümleri belirlesin
  P_[2][2] = 0.05f;
  maxBaro_ = x_[0];
  resumed_ = true;
  phase_ = pyroDone_ ? PH_DESCENT : PH_COAST;
  landRefMs_ = now_;
  landRefAlt_ = x_[0];
  ev_.event(now_, EV_RESUMED, phase_, x_[0]);
}

// ---------------------------------------------------------------- sensör arızası
void Flight::checkFaults(const SensorSample& s) {
  bool same = true, finite = true;
  for (int i = 0; i < 3; i++) {
    same &= s.acc[i] == lastA_[i] && s.gyro[i] == lastG_[i];
    finite &= isfinite(s.acc[i]) && isfinite(s.gyro[i]);
    lastA_[i] = s.acc[i];
    lastG_[i] = s.gyro[i];
  }
  sameI_ = same ? sameI_ + 1 : 0;
  imuFail_ = !finite || sameI_ >= 25;  // gerçek sensörde gürültü vardır, 0,5 s aynı değer = donmuş
  sameP_ = s.press_pa == lastP_ ? sameP_ + 1 : 0;
  lastP_ = s.press_pa;
  baroFail_ = !isfinite(s.press_pa) || s.press_pa < 30000 || s.press_pa > 110000 || sameP_ >= 50;
}

// ---------------------------------------------------------------- yönelim ve dikey süzgeç
static void rotate(const float q[4], const float v[3], float o[3]) {
  float w = q[0], x = q[1], y = q[2], z = q[3];
  float tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
  o[0] = v[0] + w * tx + y * tz - z * ty;
  o[1] = v[1] + w * ty + z * tx - x * tz;
  o[2] = v[2] + w * tz + x * ty - y * tx;
}

void Flight::padUpdate(const SensorSample& s) {
  padN_++;
  float k = padN_ < 150 ? 1.0f / padN_ : 1.0f / 150;  // ~3 s ortalama
  if (!baroFail_) {
    if (padN_ == 1) p0_ = s.press_pa;
    p0_ += k * (s.press_pa - p0_);
  }
  // Kalkış ivmesi ortalamaya karışmasın
  if (!imuFail_ && fabsf(accNorm_ - G) < 2.0f) {
    for (int i = 0; i < 3; i++) {
      accAvg_[i] += k * (s.acc[i] - accAvg_[i]);
      gyroBias_[i] += k * (s.gyro[i] - gyroBias_[i]);
    }
    // Yerçekimi yönünden eğim: gövdedeki "yukarı"yı dünyadaki yukarıya taşıyan en kısa dönüş.
    // Manyetometre yok, bu yüzden IMU'nun X ekseni rampada DOĞUYA bakacak şekilde takılmalı.
    float n = sqrtf(accAvg_[0] * accAvg_[0] + accAvg_[1] * accAvg_[1] + accAvg_[2] * accAvg_[2]);
    float ux = accAvg_[0] / n, uy = accAvg_[1] / n, uz = accAvg_[2] / n;
    float w = 1 + uz;
    if (w > 0.1f) {
      float m = sqrtf(w * w + ux * ux + uy * uy);
      q_[0] = w / m;
      q_[1] = uy / m;
      q_[2] = -ux / m;
      q_[3] = 0;
    }
  }
  insVe_ = insVn_ = 0;
}

void Flight::navUpdate(const SensorSample& s, float dt) {
  float w[3];
  for (int i = 0; i < 3; i++) w[i] = (s.gyro[i] - gyroBias_[i]) * dt * 0.5f;
  float a = q_[0], b = q_[1], c = q_[2], d = q_[3];
  q_[0] = a - b * w[0] - c * w[1] - d * w[2];
  q_[1] = b + a * w[0] + c * w[2] - d * w[1];
  q_[2] = c + a * w[1] - b * w[2] + d * w[0];
  q_[3] = d + a * w[2] + b * w[1] - c * w[0];
  float n = sqrtf(q_[0] * q_[0] + q_[1] * q_[1] + q_[2] * q_[2] + q_[3] * q_[3]);
  for (auto& v : q_) v /= n;
  float o[3];
  rotate(q_, s.acc, o);
  insVe_ += o[0] * dt;
  insVn_ += o[1] * dt;
  accUp_ = o[2] - G;
}

void Flight::kfPredict(float az, float dt, bool imuOk) {
  float qa = imuOk ? 2.0f : 30.0f;  // ivme belirsizliği, m/s²
  float dt2 = 0.5f * dt * dt;
  x_[0] += x_[1] * dt + (az - x_[2]) * dt2;
  x_[1] += (az - x_[2]) * dt;
  float F[3][3] = {{1, dt, -dt2}, {0, 1, -dt}, {0, 0, 1}}, T[3][3] = {{0}}, N[3][3] = {{0}};
  for (int i = 0; i < 3; i++)
    for (int j = 0; j < 3; j++)
      for (int k = 0; k < 3; k++) T[i][j] += F[i][k] * P_[k][j];
  for (int i = 0; i < 3; i++)
    for (int j = 0; j < 3; j++)
      for (int k = 0; k < 3; k++) N[i][j] += T[i][k] * F[j][k];
  float g[3] = {dt2, dt, 0};
  for (int i = 0; i < 3; i++)
    for (int j = 0; j < 3; j++) P_[i][j] = N[i][j] + g[i] * g[j] * qa * qa;
  P_[2][2] += 0.02f * dt;
}

void Flight::kfBaro(float h) {
  float S = P_[0][0] + 1.0f;  // barometre sapması ~1 m
  float K[3] = {P_[0][0] / S, P_[1][0] / S, P_[2][0] / S};
  float e = h - x_[0], r[3] = {P_[0][0], P_[0][1], P_[0][2]};
  for (int i = 0; i < 3; i++) {
    x_[i] += K[i] * e;
    for (int j = 0; j < 3; j++) P_[i][j] -= K[i] * r[j];
  }
}

// ---------------------------------------------------------------- evreler ve paraşüt
void Flight::setPhase(Phase p) {
  phase_ = p;
  persist();
  ev_.event(now_, EV_PHASE, p, x_[0]);
}

void Flight::firePyro(bool backup) {
  pyroOn_ = true;
  pyroMs_ = now_;
  backupUsed_ = backup;
  ev_.event(now_, EV_PYRO_ON, backup, x_[0]);
  // pyroDone_ darbe BİTİNCE kaydedilir: ateşleme akımı gerilimi düşürüp kartı yeniden
  // başlatırsa, açılışta ateşleme tekrarlanır.
  phase_ = PH_DESCENT;
  landRefMs_ = now_;
  landRefAlt_ = x_[0];
  ev_.event(now_, EV_PHASE, phase_, x_[0]);
}

void Flight::step(const SensorSample& s) {
  now_ = s.t_ms;
  float dt = started_ ? (now_ - last_) * 1e-3f : 0.02f;
  if (dt <= 0 || dt > 0.5f) dt = 0.02f;
  last_ = now_;
  started_ = true;
  accNorm_ = sqrtf(s.acc[0] * s.acc[0] + s.acc[1] * s.acc[1] + s.acc[2] * s.acc[2]);
  checkFaults(s);

  if (resumePending_) {
    tryResume(s);
    return;
  }

  if (phase_ == PH_PAD) {
    padUpdate(s);
    if (padN_ == 1) return;
  } else if (!imuFail_) {
    navUpdate(s, dt);
  }
  if (!baroFail_) baroAlt_ = pressureAlt(s.press_pa, p0_);

  // Yeniden başlatmadan sonra yönelim bilinmez; IMU'yu dikey süzgeçte kullanma.
  bool useImu = !imuFail_ && !resumed_;
  kfPredict(phase_ == PH_PAD || !useImu ? (phase_ == PH_COAST ? -G : 0) : accUp_, dt, useImu || phase_ == PH_COAST);
  if (!baroFail_) kfBaro(baroAlt_);
  if (!baroFail_ && baroAlt_ > maxBaro_) maxBaro_ = baroAlt_;

  float tf = (now_ - launchMs_) * 1e-3f;
  switch (phase_) {
    case PH_PAD: {
      launchN_ = (!imuFail_ && s.acc[2] > cfg_.launch_acc_g * G) ? launchN_ + 1 : 0;
      launchBaroN_ = (!baroFail_ && x_[0] > 30 && x_[1] > 15) ? launchBaroN_ + 1 : 0;
      if (padN_ > 25 && (launchN_ >= cfg_.launch_samples || launchBaroN_ >= 10)) {
        launchMs_ = now_ - (uint32_t)(launchN_ * dt * 1000);
        maxBaro_ = 0;
        setPhase(PH_BOOST);
      }
      break;
    }
    case PH_BOOST:
      burnN_ = (!imuFail_ && s.acc[2] < cfg_.burnout_acc_g * G) ? burnN_ + 1 : 0;
      if (burnN_ >= 5 || tf > cfg_.boost_max_s) setPhase(PH_COAST);
      break;
    default:
      break;
  }
  if ((phase_ == PH_BOOST || phase_ == PH_COAST) && !pyroDone_ && !pyroOn_) {
    apoN_ = (phase_ == PH_COAST && x_[1] <= 0) ? apoN_ + 1 : 0;
    dropN_ = (!baroFail_ && maxBaro_ - baroAlt_ > cfg_.baro_drop_m) ? dropN_ + 1 : 0;
    bool timer = tf > cfg_.backup_timer_s;
    if (tf > cfg_.min_deploy_s &&
        (apoN_ >= cfg_.apogee_samples || dropN_ >= cfg_.baro_drop_samples || timer))
      firePyro(timer);
  }
  if (pyroOn_ && now_ - pyroMs_ >= (uint32_t)(cfg_.pyro_pulse_s * 1000)) {
    pyroOn_ = false;
    pyroDone_ = true;
    persist();
    ev_.event(now_, EV_PYRO_OFF, 0, x_[0]);
  }
  if (phase_ == PH_DESCENT && pyroDone_) {
    if (fabsf(x_[0] - landRefAlt_) > 3.0f) {
      landRefAlt_ = x_[0];
      landRefMs_ = now_;
    } else if (now_ - landRefMs_ > (uint32_t)(cfg_.landed_window_s * 1000)) {
      setPhase(PH_LANDED);
    }
  }
}

// ---------------------------------------------------------------- GPS denetimi
void Flight::gpsUpdate(const GpsFix& fix, uint32_t t_ms) {
  bool had = gps_.valid;
  gps_ = fix;
  if (!fix.valid) {
    refN_ = 0;
    return;
  }
  gpsMs_ = t_ms;
  gpsEver_ = true;
  if (phase_ == PH_PAD || !had) refN_ = 0;
  if (phase_ == PH_PAD) {
    if (resumePending_) return;
    gpsPadN_++;
    gpsAlt0_ += (fix.alt_m - gpsAlt0_) / (gpsPadN_ < 100 ? gpsPadN_ : 100);
    return;
  }
  if (gpsPadN_ == 0 || phase_ == PH_LANDED) return;  // rampada hiç konum alınmadıysa kıyas noktası yok
  float g = fix.alt_m - gpsAlt0_, h = x_[0], vz = fabsf(x_[1]);
  uint16_t r = 0;
  bool vert = !baroFail_;
  if (vert && fabsf(g - h) > cfg_.gps_alt_base_m + cfg_.gps_alt_per_vz * vz + cfg_.gps_alt_per_h * fabsf(h)) r |= FL_SUS_ALT;
  // ~1 saniye önceki ölçüme göre değişimler
  if (vert && refN_) {
    int i = refN_ - 1;
    while (i > 0 && t_ms - ref_[i].t < 950) i--;
    float dt = (t_ms - ref_[i].t) * 1e-3f;
    if (dt >= 0.9f && dt < 1.6f) {
      float d = ((g - ref_[i].gps) - (h - ref_[i].kf)) / dt;
      if (fabsf(d) > cfg_.gps_dalt_mps + 0.1f * vz) r |= FL_SUS_VZ;
    }
  }
  if (refN_ == 8) {
    memmove(ref_, ref_ + 1, sizeof(GpsRef) * 7);
    refN_ = 7;
  }
  ref_[refN_++] = {t_ms, g, h};
  float tf = (t_ms - launchMs_) * 1e-3f;
  if (!imuFail_ && !resumed_ && tf < cfg_.gps_hvel_max_s) {
    float c = fix.course_deg * 0.01745329252f;
    float de = fix.speed_mps * sinf(c) - insVe_, dn = fix.speed_mps * cosf(c) - insVn_;
    if (sqrtf(de * de + dn * dn) > cfg_.gps_hvel_base + cfg_.gps_hvel_per_s * tf) r |= FL_SUS_HVEL;
  }
  gpsHist_ = (uint8_t)((gpsHist_ << 1 | (r != 0)) & 0x1F);
  int votes = 0;
  for (int i = 0; i < 5; i++) votes += gpsHist_ >> i & 1;
  if (r) {
    gpsReasons_ = r;
    gpsClean_ = 0;
  } else {
    gpsClean_++;
  }
  if (!gpsSuspect_ && votes >= cfg_.gps_vote_n) {
    gpsSuspect_ = true;
    ev_.event(t_ms, EV_GPS_SUSPECT, (uint8_t)(gpsReasons_ >> 2), h);
  } else if (gpsSuspect_ && gpsClean_ >= cfg_.gps_clear_n) {
    gpsSuspect_ = false;
    gpsReasons_ = 0;
    ev_.event(t_ms, EV_GPS_OK, 0, h);
  }
}

template <typename T>
static T sat(float v, float lo, float hi) {
  if (!(v == v)) return 0;
  return (T)(v < lo ? lo : v > hi ? hi : v);
}

void Flight::fill(Telemetry& t) const {
  t.t_ms = now_;
  t.phase = phase_;
  uint16_t f = 0;
  bool fresh = gpsEver_ && gps_.valid && now_ - gpsMs_ < 1500;
  if (fresh) f |= FL_GPS_FIX;
  if (gpsSuspect_) f |= FL_GPS_SUSPECT | gpsReasons_;
  if (gpsExcluded_) f |= FL_GPS_EXCLUDED;
  if (fresh && !gpsSuspect_ && !gpsExcluded_) f |= FL_NAV_GPS;
  if (imuFail_) f |= FL_IMU_FAIL;
  if (baroFail_) f |= FL_BARO_FAIL;
  if (pyroDone_ || pyroOn_) f |= FL_PYRO_FIRED;
  if (pyroOn_) f |= FL_PYRO_ACTIVE;
  if (backupUsed_) f |= FL_BACKUP_TIMER;
  if (resumed_) f |= FL_RESUMED;
  t.flags = f;
  t.baro_alt_cm = sat<int32_t>(baroAlt_ * 100, -1e7f, 1e7f);
  t.kf_alt_cm = sat<int32_t>(x_[0] * 100, -1e7f, 1e7f);
  t.kf_vz_cms = sat<int16_t>(x_[1] * 100, -32767, 32767);
  t.acc_norm_cms2 = sat<uint16_t>(accNorm_ * 100, 0, 65535);
  t.ins_ve_cms = sat<int16_t>(insVe_ * 100, -32767, 32767);
  t.ins_vn_cms = sat<int16_t>(insVn_ * 100, -32767, 32767);
  t.gps_lat_e7 = gps_.lat_e7;
  t.gps_lon_e7 = gps_.lon_e7;
  t.gps_alt_cm = sat<int32_t>((gps_.alt_m - gpsAlt0_) * 100, -1e7f, 1e7f);
  t.gps_speed_cms = sat<uint16_t>(gps_.speed_mps * 100, 0, 65535);
  t.gps_course_cdeg = sat<uint16_t>(gps_.course_deg * 100, 0, 36000);
  t.gps_sats = gps_.sats;
  uint32_t age = gpsEver_ ? (now_ - gpsMs_) / 100 : 255;
  t.gps_age_ds = age > 255 ? 255 : age;
}
}  // namespace sky
