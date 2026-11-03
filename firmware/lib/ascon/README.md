# Ascon-AEAD128 (NIST SP 800-232) – referans C uygulaması

Bu klasördeki `src/` dosyaları resmi **ascon-c** deposundan kopyalanmıştır:

- Kaynak: https://github.com/ascon/ascon-c
- Yol: `crypto_aead/asconaead128/ref/` (+ `tests/crypto_aead.h`)
- Commit: `446347f21b209f3921c65ece70027c366cbe1693`
- Lisans: CC0 1.0 (bkz. `LICENSE`)

`LWC_AEAD_KAT_128_128.txt` NIST bilinen cevap testleridir (KAT). Native birim
testleri (`firmware/test/test_native`) bu dosyadaki vektörlerle karşılaştırma yapar.

Dosyalar **değiştirilmeden** kullanılmalıdır. Hız için ileride
`crypto_aead/asconaead128/esp32` veya `opt32` sürümü denenebilir; H1 ölçümünde
hangi sürümün kullanıldığı rapora yazılmalıdır.
