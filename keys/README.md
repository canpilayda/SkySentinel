# Anahtarlar

Bu klasördeki `*.hex` dosyaları `.gitignore` ile depodan hariç tutulur.

Geliştirme anahtarı üretmek için:

```bash
python -m common.keygen > keys/dev_key.hex
```

- Aynı anahtar ESP32'ye **kablolu** olarak (seri port, uçuş öncesi) yüklenir ve
  NVS'de saklanır (`firmware/src/key_store.cpp`). Telsizden asla gönderilmez.
- Yer istasyonunda anahtarı yalnızca `ground/receiver.py` ve
  `agent/mcp_server.py` (komut gönderen araç) okur. Claude ajanı anahtarı görmez.
- Wokwi'de ilk denemelerde `firmware/include/config.h` içindeki
  `DEV_KEY` kullanılır; final demosunda NVS yolu gösterilmelidir.
