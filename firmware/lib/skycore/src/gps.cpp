#include "gps.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
namespace sky {
static int hexv(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  return -1;
}

// "3743.1234","N" -> derece*1e7. Tam sayıyla hesaplanır: float yalnızca ~1 m çözünürlük verirdi.
static bool parseCoord(const char* v, const char* hemi, int32_t limit, int32_t& out) {
  const char* dot = strchr(v, '.');
  size_t ip = dot ? (size_t)(dot - v) : strlen(v);
  if (ip < 3 || ip > 5) return false;
  int64_t whole = 0, frac = 0;
  for (size_t i = 0; i < ip; i++) {
    if (v[i] < '0' || v[i] > '9') return false;
    whole = whole * 10 + (v[i] - '0');
  }
  int digits = 0;
  if (dot)
    for (const char* p = dot + 1; *p && digits < 7; p++, digits++) {
      if (*p < '0' || *p > '9') return false;
      frac = frac * 10 + (*p - '0');
    }
  while (digits++ < 7) frac *= 10;
  int64_t minE7 = (whole % 100) * 10000000LL + frac;
  int64_t v7 = (whole / 100) * 10000000LL + minE7 / 60;
  if (v7 > (int64_t)limit * 10000000LL || (whole % 100) >= 60) return false;
  if (*hemi == 'S' || *hemi == 'W') v7 = -v7;
  out = (int32_t)v7;
  return true;
}

bool NmeaParser::sentence(const char* s, uint32_t n) {
  char b[100];
  while (n && (s[n - 1] == '\r' || s[n - 1] == '\n')) n--;
  if (n < 10 || n >= sizeof b || s[0] != '$' || s[n - 3] != '*') { errors_++; return false; }
  uint8_t c = 0;
  for (uint32_t i = 1; i < n - 3; i++) c ^= (uint8_t)s[i];
  int hi = hexv(s[n - 2]), lo = hexv(s[n - 1]);
  if (hi < 0 || lo < 0 || c != (hi << 4 | lo)) { errors_++; return false; }
  memcpy(b, s, n - 3);
  b[n - 3] = 0;
  char* f[20];
  int nf = 0;
  f[nf++] = b;
  for (char* p = b; *p && nf < 20; p++)
    if (*p == ',') { *p = 0; f[nf++] = p + 1; }
  if (strlen(f[0]) != 6) return false;
  if (!strcmp(f[0] + 3, "RMC") && nf >= 9) {
    if (f[2][0] == 'A') {
      float kn = strtof(f[7], nullptr), crs = strtof(f[8], nullptr);
      if (isfinite(kn) && kn >= 0 && kn < 2000) fix_.speed_mps = kn * 0.514444f;
      if (isfinite(crs) && crs >= 0 && crs <= 360) fix_.course_deg = crs;
    }
    return false;
  }
  if (!strcmp(f[0] + 3, "GGA") && nf >= 10) {
    fix_.valid = false;
    fix_.sats = (uint8_t)atoi(f[7]);
    if (atoi(f[6]) > 0) {
      int32_t la, lo2;
      float alt = strtof(f[9], nullptr);
      if (parseCoord(f[2], f[3], 90, la) && parseCoord(f[4], f[5], 180, lo2) && isfinite(alt) &&
          fabsf(alt) < 50000) {
        fix_.lat_e7 = la;
        fix_.lon_e7 = lo2;
        fix_.alt_m = alt;
        fix_.valid = true;
      } else {
        errors_++;
      }
    }
    return true;
  }
  return false;
}
}  // namespace sky
