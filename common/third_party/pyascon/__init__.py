"""pyascon (https://github.com/meichlseder/pyascon, commit ed24e54, CC0).

PyPI'daki `ascon` paketi (0.0.9) eski Ascon-128 sürümüdür ve ESP32'deki
asconaead128 ile UYUMSUZDUR. Bu yüzden SP 800-232 uyumlu pyascon buraya
kopyalanmıştır.
"""
from .ascon import ascon_encrypt, ascon_decrypt  # noqa: F401
