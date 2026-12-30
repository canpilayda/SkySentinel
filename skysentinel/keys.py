"""Anahtar üretme ve karta yükleme.

  python -m skysentinel.keys uret                       gizli/anahtar.hex dosyasını oluşturur
  python -m skysentinel.keys yukle --port COM3          kabloyla karta yazar (yalnızca rampada kabul edilir)
"""
import argparse
import os
import pathlib
import secrets
import time

from . import protocol as P

DIR = pathlib.Path(__file__).resolve().parents[1] / "gizli"
KEYFILE, TOKEN, EPOCH = DIR / "anahtar.hex", DIR / "operator.pin", DIR / "yer_sayac.json"


def write_secret(path, text):
    path.parent.mkdir(exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def load_key(create=True):
    if not KEYFILE.exists():
        if not create:
            raise SystemExit("Anahtar yok: python -m skysentinel.keys uret")
        write_secret(KEYFILE, secrets.token_hex(16))
    return bytes.fromhex(KEYFILE.read_text().strip())


def load_pin():
    """Operatör PIN'i. Onaylar bununla verilir; ajan bu dosyayı görmemeli."""
    if not TOKEN.exists():
        write_secret(TOKEN, f"{secrets.randbelow(10**6):06d}")
    return TOKEN.read_text().strip()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("islem", choices=["uret", "yukle"])
    a.add_argument("--port", default="rfc2217://localhost:4000")
    x = a.parse_args()
    if x.islem == "uret":
        if KEYFILE.exists():
            raise SystemExit(f"{KEYFILE} zaten var. Değiştirmek istiyorsan önce kendin sil.")
        load_key()
        print("Anahtar üretildi:", KEYFILE)
        return
    from .vehicle import SerialVehicle
    v = SerialVehicle(x.port)
    v.feed(P.frame(P.FT_KEY, load_key(False)))
    end = time.time() + 5
    while time.time() < end:
        for t, d in v.read():
            if t == P.FT_EVENT and P.EVENT.unpack(d)[1] == 7:
                print("Kart anahtarı kaydetti." if P.EVENT.unpack(d)[2] else "Kart anahtarı KAYDEDEMEDİ.")
                return
        time.sleep(0.05)
    print("Karttan yanıt gelmedi. Port doğru mu, kart rampada (PAD) evresinde mi?")


if __name__ == "__main__":
    main()
