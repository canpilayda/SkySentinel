// Aynı uçuş yazılımını PC'de paylaşılan kütüphane olarak çalıştırır (Python: vehicle.HostVehicle).
#include <chrono>
#include <map>
#include <string>
#include <string.h>
#include <vector>
#include "../lib/skycore/src/app.h"
using namespace sky;
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif

static uint32_t hostMicros() {
  using namespace std::chrono;
  return (uint32_t)duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
struct RamStore : Store {
  std::map<std::string, std::vector<uint8_t>> m;
  bool broken = false;
  bool save(const char* k, const void* d, size_t n) override {
    if (broken) return false;
    m[k].assign((const uint8_t*)d, (const uint8_t*)d + n);
    return true;
  }
  bool load(const char* k, void* d, size_t n) override {
    auto i = m.find(k);
    if (i == m.end() || i->second.size() != n) return false;
    memcpy(d, i->second.data(), n);
    return true;
  }
};
struct Buf : FrameOut {
  std::vector<uint8_t> b;
  void frame(uint8_t t, const void* d, size_t n) override {
    uint8_t f[FRAME_MAX + 5];
    size_t k = frameEncode(t, d, n, f, sizeof f);
    b.insert(b.end(), f, f + k);
  }
};
struct Vehicle {
  Config cfg;
  RamStore store;
  Buf out;
  FrameParser parser;
  FlightSide* fs = nullptr;
  LinkSide* ls = nullptr;
  Telemetry snap{};
  bool linkDead = false;
  void boot() {
    delete fs;
    delete ls;
    parser = FrameParser();
    snap = Telemetry{};
    fs = new FlightSide(cfg, store, out);
    ls = new LinkSide(cfg, store, out, hostMicros);
    fs->flight.begin();
    ls->link.begin();
    fs->event(0, EV_BOOT, 0, 0);
  }
  ~Vehicle() { delete fs; delete ls; }
};
API Vehicle* sky_new() { auto* v = new Vehicle; v->boot(); return v; }
API void sky_free(Vehicle* v) { delete v; }
API void sky_restart(Vehicle* v) { v->boot(); }
API void sky_set_link_dead(Vehicle* v, int d) { v->linkDead = d; }
API void sky_set_store_broken(Vehicle* v, int d) { v->store.broken = d; }
API void sky_set_lockout(Vehicle* v, int d) { v->cfg.lockout = d; }
API int sky_pyro(Vehicle* v) { return v->fs->flight.pyro(); }
API int sky_phase(Vehicle* v) { return v->fs->flight.phase(); }
API int sky_epoch(Vehicle* v) { return v->ls->link.epoch(); }
API void sky_feed(Vehicle* v, const uint8_t* d, size_t n) {
  for (size_t i = 0; i < n; i++) {
    if (!v->parser.push(d[i])) continue;
    uint8_t t = v->parser.type();
    const uint8_t* p = v->parser.data();
    size_t k = v->parser.size();
    if (t == FT_RESTART) { v->boot(); return; }
    if (t == FT_SENSOR || t == FT_GPS || t == FT_NEW_FLIGHT) {
      if (v->fs->onFrame(t, p, k)) {
        v->fs->flight.fill(v->snap);
        if (!v->linkDead) v->ls->tick(v->snap, 0);
        v->fs->flight.setGpsExcluded(v->ls->gpsExcluded());
      }
    } else if (!v->linkDead) {
      v->ls->onFrame(t, p, k, v->snap);
    }
  }
}
API size_t sky_read(Vehicle* v, uint8_t* d, size_t cap) {
  size_t n = v->out.b.size() < cap ? v->out.b.size() : cap;
  memcpy(d, v->out.b.data(), n);
  v->out.b.erase(v->out.b.begin(), v->out.b.begin() + n);
  return n;
}
API void sky_aead_encrypt(const uint8_t* k, const uint8_t* n, const uint8_t* ad, size_t al, const uint8_t* p, size_t pl, uint8_t* o) {
  aeadEncrypt(k, n, ad, al, p, pl, o);
}
API int sky_aead_decrypt(const uint8_t* k, const uint8_t* n, const uint8_t* ad, size_t al, const uint8_t* c, size_t cl, uint8_t* o) {
  return aeadDecrypt(k, n, ad, al, c, cl, o);
}
