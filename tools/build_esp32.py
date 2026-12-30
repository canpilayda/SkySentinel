"""PlatformIO olmadan firmware derleme (arduino-esp32 2.0.17 + xtensa gcc 8.4.0).
Yalnızca QEMU testi için; normalde `pio run` kullan.
  python tools/build_esp32.py <arac_klasoru> <hil|sensor|linkhang> <cikti>"""
import concurrent.futures as cf, pathlib, subprocess, sys
T, env, out = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2], pathlib.Path(sys.argv[3]).resolve()
FW = pathlib.Path(__file__).resolve().parents[1] / "firmware"
CORE = T / "esp32-2.0.17"; SDK = CORE / "tools/sdk/esp32"; GCC = str(T / "xtensa-esp32-elf/bin/xtensa-esp32-elf-")
props = dict(l.split("=", 1) for l in (CORE / "platform.txt").read_text().splitlines() if "=" in l and not l.startswith("#"))
fl = lambda k: [x if x.startswith("-D") else x.strip("\"") for x in props[k].replace("{compiler.sdk.path}", str(SDK)).split()]
defs = ["-DF_CPU=240000000L", "-DARDUINO=10812", "-DARDUINO_ESP32_DEV", "-DARDUINO_ARCH_ESP32", '-DARDUINO_BOARD="ESP32_DEV"',
        '-DARDUINO_VARIANT="esp32"', "-DARDUINO_PARTITION_default", "-DESP32", "-DCORE_DEBUG_LEVEL=0", "-DARDUINO_USB_CDC_ON_BOOT=0",
        "-DARDUINO_RUNNING_CORE=1", "-DARDUINO_EVENT_RUNNING_CORE=1",
        "-DSKY_HIL=%d" % (env != "sensor")] + (["-DSKY_TEST_LINK_HANG=12000"] if env == "linkhang" else [])
libs = [CORE / "libraries" / n / "src" for n in ("Wire", "SPI", "Preferences")] + [T / "Adafruit_SSD1306", T / "Adafruit-GFX-Library", T / "Adafruit_BusIO"]
inc = [f"-I{SDK}/dio_qspi/include", f"-I{CORE}/cores/esp32", f"-I{CORE}/variants/esp32"] + [f"-I{p}" for p in libs + [FW/"src", FW/"lib/skycore/src", FW/"lib/ascon/src"]]
srcs = [p for p in (CORE / "cores/esp32").rglob("*") if p.suffix in (".c", ".cpp", ".S")]
for l in libs: srcs += [p for p in l.glob("*") if p.suffix in (".c", ".cpp")]
for d in ("src", "lib/skycore/src", "lib/ascon/src"): srcs += [p for p in (FW / d).glob("*") if p.suffix in (".c", ".cpp")]
out.mkdir(parents=True, exist_ok=True)
def cc(i_s):
    i, s = i_s; kind = {".c": "c", ".cpp": "cpp", ".S": "S"}[s.suffix]; o = out / f"{i:03d}_{s.name}.o"
    mine = str(FW) in str(s)
    if not mine and o.exists(): return o
    cmd = [GCC + ("g++" if kind == "cpp" else "gcc")] + fl("compiler.cpreprocessor.flags.esp32") + inc + defs + fl(f"compiler.{kind}.flags.esp32") + ["-O2" if mine else "-Os", "-Wall" if mine else "-w", str(s), "-o", str(o)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or (mine and "warning" in r.stderr): print(s.name, r.stderr[-1500:])
    if r.returncode: raise SystemExit(1)
    return o
with cf.ThreadPoolExecutor(4) as ex: objs = list(ex.map(cc, enumerate(srcs)))
elf = out / "firmware.elf"
subprocess.run([GCC + "g++", f"-L{SDK}/lib", f"-L{SDK}/ld", f"-L{SDK}/dio_qspi"] + [x for x in fl("compiler.c.elf.flags.esp32") if "cref" not in x] + ["-Wl,--start-group"] + list(map(str, objs)) + fl("compiler.c.elf.libs.esp32") + ["-Wl,--end-group", "-Wl,-EL", "-o", str(elf)], check=True)
es = [sys.executable, "-m", "esptool", "--chip", "esp32"]
fa = ["--flash-mode", "dio", "--flash-freq", "40m", "--flash-size", "4MB"]
run = lambda *a: subprocess.run(list(a), check=True, stdout=subprocess.DEVNULL)
run(*es, "elf2image", *fa, "--elf-sha256-offset", "0xb0", "-o", str(out/"firmware.bin"), str(elf))
run(*es, "elf2image", *fa, "-o", str(out/"boot.bin"), str(SDK/"bin/bootloader_dio_40m.elf"))
run(sys.executable, str(CORE/"tools/gen_esp32part.py"), "-q", str(CORE/"tools/partitions/default.csv"), str(out/"part.bin"))
run(*es, "merge-bin", "--pad-to-size", "4MB", "-o", str(out/"flash.bin"), *fa, "0x1000", str(out/"boot.bin"), "0x8000", str(out/"part.bin"), "0xe000", str(CORE/"tools/partitions/boot_app0.bin"), "0x10000", str(out/"firmware.bin"))
subprocess.run([GCC + "size", str(elf)])
