#include "key_store.h"

#include <Preferences.h>
#include <string.h>

#include "config.h"

namespace key_store {

static const char* NS = "skysentinel";

bool load_key(uint8_t key[16]) {
  Preferences p;
  p.begin(NS, true);
  size_t n = p.getBytes("key", key, 16);
  p.end();
  if (n == 16) return true;
  memcpy(key, DEV_KEY, 16);
  return false;
}

bool provision_key(const uint8_t key[16]) {
  Preferences p;
  p.begin(NS, false);
  size_t n = p.putBytes("key", key, 16);
  p.end();
  return n == 16;
}

uint32_t load_uplink_last() {
  Preferences p;
  p.begin(NS, true);
  uint32_t v = p.getUInt("up_last", 0);
  p.end();
  return v;
}

void save_uplink_last(uint32_t v) {
  Preferences p;
  p.begin(NS, false);
  p.putUInt("up_last", v);
  p.end();
}

uint32_t NvsCounterStore::loadLimit() {
  Preferences p;
  p.begin(NS, true);
  uint32_t v = p.getUInt("tx_limit", 0);
  p.end();
  return v;
}

void NvsCounterStore::saveLimit(uint32_t limit) {
  Preferences p;
  p.begin(NS, false);
  p.putUInt("tx_limit", limit);
  p.end();
}

}  // namespace key_store
