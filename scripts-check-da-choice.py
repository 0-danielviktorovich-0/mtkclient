#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Проверка выбора DA БЕЗ ЖЕЛЕЗА: полный путь mtk.py --loader → ArgHandler →
# DAconfig/parse_da_loader → setup() → set_da() для hwcode 0x813 (MT6785/begonia).
# Запуск: python3 scripts-check-da-choice.py [путь-к-DA-паку]
import logging
import os
import struct
import sys
from types import SimpleNamespace

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mtkclient.config.mtk_config import MtkConfig
from mtkclient.config.brom_config import DAmodes
from mtkclient.Library.DA.mtk_daloader import DAloader
from mtkclient.Library.DA.daconfig import DAconfig

SPFT_PACK = os.path.expanduser(
    "~/begonia-kernel-research/brom-fix/da/DA_6765_6785_6768_6873_6885_6853.bin")
V6_PACK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "mtkclient", "Loader", "MTK_DA_V6.bin")
PRELOADER = os.path.expanduser(
    "~/begonia-kernel-research/avb-rescue/preloader_ufs.img")

HWCODE = 0x813  # begonia / MT6785


def check_pack(pack_path, label):
    print("=" * 72)
    print(f"[{label}] --loader = {pack_path}")
    print("=" * 72)

    # 1. Разбор заголовка пака (какие маркеры видит parse_da_loader)
    with open(pack_path, "rb") as f:
        hdr = f.read(0x68)
        f.seek(0x68)
        count_da = struct.unpack("<I", f.read(4))[0]
    print(f"[pack] size={os.path.getsize(pack_path)} count_da={count_da}")
    print(f"[pack] 'MTK_DA_v6' в заголовке (0x68 байт): {b'MTK_DA_v6' in hdr}")
    print(f"[pack] заголовок: {bytes(b if 32 <= b < 127 else 0x2E for b in hdr[:64]).decode()}")

    # 2. Config + ArgHandler-эквивалент (после фикса argparse в mtk.py)
    config = MtkConfig(loglevel=logging.INFO, gui=None, guiprogress=None)
    config.loader = pack_path                      # как ArgHandler: args.loader
    if os.path.exists(PRELOADER):
        config.preloader = open(PRELOADER, "rb").read()  # как ArgHandler
        config.preloader_filename = PRELOADER

    # 3. DAloader.__init__ → DAconfig → parse_da_loader (как в живой сессии)
    fake_port = SimpleNamespace(usbwrite=lambda x: True, usbread=lambda n: b"",
                                echo=lambda x: True, rbyte=lambda n: b"",
                                rdword=lambda: 0, rword=lambda: 0)
    fake_mtk = SimpleNamespace(config=config, port=fake_port)
    dac = DAconfig(mtk=fake_mtk, loader=config.loader, preloader=config.preloader,
                   loglevel=logging.INFO)
    print(f"[dasetup] hw_codes: {sorted(hex(k) for k in dac.dasetup)}")
    entries = dac.dasetup.get(config.chipconfig.dacode, []) \
        if config.chipconfig.dacode else []
    for e in dac.dasetup.get(0x6785, []):
        print(f"[dasetup] 0x6785: {e!r} v6={e.v6} file={os.path.basename(e.loader)}")

    # 4. init_hwcode(0x813) (handshake) → setup() → set_da() — как upload_da()
    config.init_hwcode(HWCODE)
    print(f"[chipconfig] hwcode={hex(config.hwcode)} dacode={hex(config.chipconfig.dacode)} "
          f"damode(дефолт)={config.chipconfig.damode} "
          f"(LEGACY={DAmodes.LEGACY}, XFLASH={DAmodes.XFLASH}, XML={DAmodes.XML})")

    daloader = DAloader.__new__(DAloader)  # без повторного DAconfig
    daloader.mtk = fake_mtk
    daloader.config = config
    daloader.daconfig = dac
    daloader.loglevel = logging.INFO
    daloader.patch = False
    daloader.flashmode = None
    daloader.da = None
    fake_mtk.daloader = daloader

    chosen = dac.setup()
    if chosen is None:
        print("[setup] da_loader НЕ выбран (hw 0x6785 отсутствует в паке) — "
              "upload_da() завершится ошибкой 'No valid da loader found'")
        print(f"[setup] damode после setup: {config.chipconfig.damode}")
        return

    print(f"[setup] выбран DA: {chosen!r}")
    print(f"[setup] файл: {os.path.basename(chosen.loader)}  v6={chosen.v6}")
    print(f"[setup] damode после setup: {config.chipconfig.damode}")

    # 5. set_da(): выбор режима по damode / da_loader.v6
    daloader.set_da()
    mode_name = {DAmodes.LEGACY: "LEGACY", DAmodes.XFLASH: "XFLASH",
                 DAmodes.XML: "XML"}.get(daloader.flashmode, str(daloader.flashmode))
    print(f"[set_da] flashmode = {mode_name}, класс DA = {type(daloader.da).__name__}")
    if daloader.flashmode == DAmodes.XML:
        print("[set_da] ИТОГ: XML-DA загружен → 'da ramtest' пойдёт в xml_cmd.cmd_ram_test (RAM-TEST)")
    else:
        print("[set_da] ИТОГ: режим НЕ XML → 'da ramtest' откажет: "
              "'Device is not in xml mode, cannot run ram test cmd.'")
    print()


if __name__ == "__main__":
    pack = sys.argv[1] if len(sys.argv) > 1 else SPFT_PACK
    check_pack(pack, "SPFT-пак (наш --loader из батареи)")
    if pack != V6_PACK:
        check_pack(V6_PACK, "стоковый XML-пак mtkclient (для сравнения)")
