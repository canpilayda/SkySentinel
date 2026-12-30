"""Uçuş bilgisayarına bağlanmanın yolları. Hepsi aynı arayüzü sunar: feed(bytes), read() -> [(tür, veri)].

HostVehicle   : aynı C++ uçuş kodu PC'de (toplu deneyler için, saniyede binlerce adım)
SerialVehicle : Wokwi (rfc2217://localhost:4000), QEMU (socket://localhost:5555) veya gerçek kart (COM3)
"""
import ctypes as C
import os
import pathlib
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from . import protocol as P

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXT = {"Windows": ".dll", "Darwin": ".dylib"}.get(platform.system(), ".so")
LIB = ROOT / "build" / f"skysentinel{EXT}"


def build_host(force=False):
    """Uçuş kodunu PC için derler. g++/clang++ yoksa `pip install ziglang` yeterli."""
    fw = ROOT / "firmware"
    src = [fw / "native/capi.cpp", *sorted((fw / "lib/skycore/src").glob("*.cpp"))]
    csrc = [fw / "lib/ascon/src/aead.c", fw / "lib/ascon/src/permutations.c"]
    deps = src + csrc + list((fw / "lib").rglob("*.h"))
    if not force and LIB.exists() and all(LIB.stat().st_mtime >= d.stat().st_mtime for d in deps):
        return LIB
    LIB.parent.mkdir(exist_ok=True)
    if shutil.which("g++") and shutil.which("gcc"):
        cc, cxx = ["gcc"], ["g++"]
    elif shutil.which("clang++"):
        cc, cxx = ["clang"], ["clang++"]
    else:
        try:
            import ziglang  # noqa: F401
        except ImportError:
            raise SystemExit("C++ derleyicisi yok. Şunu çalıştır: pip install ziglang")
        z = [sys.executable, "-m", "ziglang"]
        cc, cxx = z + ["cc"], z + ["c++"]
    pic = [] if EXT == ".dll" else ["-fPIC"]
    with tempfile.TemporaryDirectory() as d:
        objs = []
        for c in csrc:
            o = str(pathlib.Path(d) / (c.stem + ".o"))
            subprocess.run([*cc, "-O2", *pic, "-c", str(c), "-o", o], check=True)
            objs.append(o)
        tmp = LIB.with_name(f"tmp{os.getpid()}{EXT}")   # aynı anda derleyen süreçler çakışmasın
        subprocess.run([*cxx, "-std=c++11", "-O2", *pic, "-shared", f"-I{fw}/lib/ascon/src", *map(str, src), *objs,
                        "-o", str(tmp)], check=True)
        tmp.replace(LIB)
    return LIB


_lib = None


def lib():
    global _lib
    if _lib is None:
        L = C.CDLL(str(build_host()))
        sz, p = C.c_size_t, C.c_void_p
        L.sky_new.restype = p
        for f in ("sky_free", "sky_restart", "sky_pyro", "sky_phase", "sky_epoch"):
            getattr(L, f).argtypes = [p]
        for f in ("sky_set_link_dead", "sky_set_store_broken", "sky_set_lockout"):
            getattr(L, f).argtypes = [p, C.c_int]
        L.sky_feed.argtypes = [p, C.c_char_p, sz]
        L.sky_read.argtypes = [p, C.c_char_p, sz]
        L.sky_read.restype = sz
        b = C.c_char_p
        L.sky_aead_encrypt.argtypes = [b, b, b, sz, b, sz, b]
        L.sky_aead_decrypt.argtypes = [b, b, b, sz, b, sz, b]
        _lib = L
    return _lib


def c_encrypt(k, n, ad, pt):
    out = C.create_string_buffer(len(pt) + 16)
    lib().sky_aead_encrypt(k, n, ad, len(ad), pt, len(pt), out)
    return out.raw


def c_decrypt(k, n, ad, ct):
    if len(ct) < 16:
        return None
    out = C.create_string_buffer(max(1, len(ct) - 16))
    return out.raw[:len(ct) - 16] if lib().sky_aead_decrypt(k, n, ad, len(ad), ct, len(ct), out) else None


class HostVehicle:
    realtime = False

    def __init__(self, fast_crypto=True):
        self.L = lib()
        self.h = self.L.sky_new()
        self.parser = P.FrameParser()
        self.buf = C.create_string_buffer(65536)
        if fast_crypto:   # Python tarafı da C'deki Ascon'u kullansın (toplu deney hızı)
            P.Crypto.encrypt, P.Crypto.decrypt = staticmethod(c_encrypt), staticmethod(c_decrypt)

    def feed(self, data):
        self.L.sky_feed(self.h, data, len(data))

    def read(self):
        n = self.L.sky_read(self.h, self.buf, 65536)
        return self.parser.feed(self.buf.raw[:n]) if n else []

    def pyro(self):
        return bool(self.L.sky_pyro(self.h))

    def restart(self):
        self.L.sky_restart(self.h)

    def link_dead(self, on=True):
        self.L.sky_set_link_dead(self.h, on)

    def store_broken(self, on=True):
        self.L.sky_set_store_broken(self.h, on)

    def lockout(self, on=True):
        self.L.sky_set_lockout(self.h, on)

    def close(self):
        if self.h:
            self.L.sky_free(self.h)
            self.h = None


class SerialVehicle:
    """Gerçek zamanlı çalışır. Ateşleme çıkışı FT_EVENT çerçevelerinden izlenir."""
    realtime = True

    def __init__(self, url="rfc2217://localhost:4000", baud=115200):
        import serial
        self.s = serial.serial_for_url(url, baudrate=baud, timeout=0)
        self.parser = P.FrameParser()
        self._pyro = False
        # Emülatör soketi hat hızını taklit etmez; ESP32'nin 128 baytlık FIFO'su bir anda taşar ve
        # QEMU alımı durdurur. Bu yüzden socket:// için baytları gerçek 115200 hızında gönderiyoruz.
        self.q = queue.Queue() if url.startswith("socket://") else None
        if self.q:
            threading.Thread(target=self._writer, args=(baud,), daemon=True).start()

    def _writer(self, baud):
        n = 32
        while True:
            d = self.q.get()
            if d is None:
                return
            for i in range(0, len(d), n):
                try:
                    self.s.write(d[i:i + n])
                except Exception:
                    return
                time.sleep(n * 10 / baud)

    def feed(self, data):
        self.q.put(data) if self.q else self.s.write(data)

    def read(self):
        # socket:// için in_waiting en çok 1 döner; sabit büyüklükte, beklemeden okuyoruz.
        frames = self.parser.feed(self.s.read(4096))
        for t, d in frames:
            if t == P.FT_EVENT and len(d) == P.EVENT.size:
                ev = P.EVENT.unpack(d)[1]
                self._pyro = True if ev == 3 else False if ev == 4 else self._pyro
        return frames

    def pyro(self):
        return self._pyro

    def restart(self):
        self.feed(P.frame(P.FT_RESTART))

    def close(self):
        if self.q:
            self.q.put(None)
        self.s.close()


def connect(where="host"):
    """host | wokwi | COM3 | /dev/ttyUSB0 | socket://... | rfc2217://..."""
    if where == "host":
        return HostVehicle()
    return SerialVehicle("rfc2217://localhost:4000" if where == "wokwi" else where)
