"""
USB Serial Direct Uploader for Trisuka Controller (ESP32-S3):
- Hardware Baudrate: 2000000
- Discovery Handshake: 'TRZK_INFO?\n'
  Firmware response: 'TRZK_DEV:<TIPE_DEV>|<SSID>|<TOTAL_LEDS>|<FRAME_BYTES>|<SD_READY>|<B1_CNT>,<B2_CNT>,<B3_CNT>,<B4_CNT>'
- Chunked Binary Upload Protocol:
  1. Header: 'TRZK_UP:<target_kode>|<nama_klip.bin>|<total_bytes>\n'
  2. Wait for 'READY'
  3. Send chunks of 65536 bytes (64 KB) in 16 KB sub-writes, wait for 'OK' after each 64 KB block
  4. Wait for 'DONE'
"""

import os
import io
import sys
import zlib
import struct
import time
import threading
import contextlib
import numpy as np
import subprocess
import serial
import serial.tools.list_ports
SERIAL_AVAILABLE = True
from typing import List, Dict, Optional, Tuple
from PySide6.QtCore import QObject, Signal, QThread

_MTFW_MAGIC = b"MTFW\x01\x26\xa5\x5a"
_TRZK_MAGIC = b"TRZK\x09\x26\xa5\x5a"
_MTFW_MASTER_KEY = bytes([
    0x54, 0x52, 0x5A, 0x4B, 0x9E, 0x37, 0x79, 0xB9,
    0x7F, 0x4A, 0x7C, 0x15, 0xF3, 0x9C, 0xC0, 0x60,
])


def extract_mtfw_for_esptool(fw_data: bytes) -> bytes:
    """
    Extracts and CRC32-verifies the raw ESP32-S3 application image (starts with 0xE9)
    from an encrypted .mtfw/.trzk package or validates a raw .bin image.
    """
    if not fw_data or len(fw_data) < 16384:
        raise ValueError("Ukuran file firmware tidak valid.")
    magic = fw_data[:8]
    if magic in (_MTFW_MAGIC, _TRZK_MAGIC):
        if len(fw_data) < 24:
            raise ValueError("Header .mtfw tidak lengkap.")
        fw_size, html_size, salt, payload_crc = struct.unpack("<IIII", fw_data[8:24])
        if fw_size < 16384 or (24 + fw_size + html_size) > len(fw_data):
            raise ValueError("Header .mtfw rusak atau ukuran tidak cocok.")
        enc_slice = fw_data[24 : 24 + fw_size + html_size]
        # Pure vectorized byte decryption matching decryptTrzkByte() in firmware
        pos = np.arange(len(enc_slice), dtype=np.uint32)
        arr = np.frombuffer(enc_slice, dtype=np.uint8).astype(np.uint32)
        k = np.frombuffer(_MTFW_MASTER_KEY, dtype=np.uint8)[pos & 0x0F].astype(np.uint32)
        s = (salt >> ((pos & 3) * 8)) & 0xFF
        mix = ((pos * np.uint32(0x45D9F3B)) ^ np.uint32(salt)) & np.uint32(0xFFFFFFFF)
        m = ((mix >> 16) ^ (mix & 0xFF)) & 0xFF
        unx = arr ^ ((k + s) & 0xFF) ^ m
        dec_all = (((unx >> 3) | (unx << 5)) & 0xFF).astype(np.uint8).tobytes()
        if (zlib.crc32(dec_all) & 0xFFFFFFFF) != payload_crc:
            raise ValueError("Verifikasi CRC32 paket .mtfw gagal (file rusak / kunci salah).")
        dec_fw = dec_all[:fw_size]
        if not dec_fw or dec_fw[0] != 0xE9:
            raise ValueError("Payload firmware .mtfw bukan paket MixTrix Core yang valid.")
        return dec_fw
    if fw_data[0] == 0xE9:
        return fw_data
    raise ValueError("Format firmware tidak dikenali (harus paket .mtfw / .trzk resmi).")


def _rle3_encode_block(block_bytes: memoryview) -> bytes:
    """Encodes a multiple-of-3 RGB byte slice into TRZK-RLE3 tokens (1..128 pixel runs)."""
    n = len(block_bytes)
    if n == 0 or (n % 3) != 0:
        return b""
    arr = np.frombuffer(block_bytes, dtype=np.uint8).reshape(-1, 3)
    n_pix = len(arr)
    diff = np.any(arr[1:] != arr[:-1], axis=1)
    starts = np.concatenate(([0], np.flatnonzero(diff) + 1, [n_pix]))
    lens = np.diff(starts)

    starts_l = starts.tolist()
    lens_l = lens.tolist()
    n_runs = len(lens_l)
    out = bytearray()
    i = 0
    while i < n_runs:
        rl = lens_l[i]
        st = starts_l[i]
        if rl >= 2:
            rgb = block_bytes[st * 3 : st * 3 + 3]
            rem = rl
            while rem > 0:
                cnt = 128 if rem > 128 else rem
                out.append(0x80 | (cnt - 1))
                out.extend(rgb)
                rem -= cnt
            i += 1
        else:
            lit_start = st
            lit_cnt = 0
            while i < n_runs and lens_l[i] == 1 and lit_cnt < 128:
                lit_cnt += 1
                i += 1
            out.append(lit_cnt - 1)
            out.extend(block_bytes[lit_start * 3 : (lit_start + lit_cnt) * 3])
    return bytes(out)


def pack_trzk_upz_stream(data_bytes: bytes, frame_bytes: int = 4056) -> bytes:
    """
    Packs raw RGB binary animation into lossless 32,256-byte (10,752 RGB pixels) TRZK-RLE3 framed blocks.
    Preserves exact 24-bit color fidelity for flashes, fades, and custom palettes
    matching the pure-C decompressRle3Block() decoder in firmware.
    Each block header: <BBHH (magic=0x5A, mode=0|1, raw_len, pay_len).
    """
    n_total = len(data_bytes)
    if n_total == 0:
        return b""

    mv = memoryview(data_bytes)
    out = bytearray()
    block_sz = 32256  # Exact 63x512 SD sector alignment AND exact 10752x3 RGB pixel multiple!
    for off in range(0, n_total, block_sz):
        block = mv[off : off + block_sz]
        raw_len = len(block)
        comp = _rle3_encode_block(block) if (raw_len % 3 == 0) else b""
        if len(comp) > 0 and len(comp) < raw_len - 8 and len(comp) <= 34000:
            out.extend(struct.pack("<BBHH", 0x5A, 1, raw_len, len(comp)))
            out.extend(comp)
        else:
            out.extend(struct.pack("<BBHH", 0x5A, 0, raw_len, raw_len))
            out.extend(block)
    return bytes(out)

def configure_serial_dtr_rts(ser, port_name: str):
    """Applies DTR=True only on Native USB CDC ports; keeps DTR/RTS=False on UART COM bridges so chip won't reset."""
    try:
        if is_native_usb_cdc(port_name):
            ser.rts = False
            ser.dtr = True
        else:
            ser.dtr = False
            ser.rts = False
    except Exception:
        pass


def is_native_usb_cdc(port_name: str) -> bool:
    """Detects if port is ESP32 Native USB CDC rather than a USB-UART bridge."""
    if not port_name:
        return False
    clean = port_name.replace("\\\\.\\", "").strip().upper()
    try:
        for p in serial.tools.list_ports.comports():
            if p.device.upper() == clean:
                if getattr(p, "vid", None) == 0x303A:
                    return True
                hw = (p.hwid or "").upper() + " " + (p.description or "").upper()
                if "303A" in hw or "USB JTAG" in hw or "CDC" in hw or "N16R8" in hw:
                    return True
    except Exception:
        pass
    return False


def is_cp210x_bridge(port_name: str) -> bool:
    """Detects Silicon Labs CP210x USB-UART bridge (ESP32 DevKitV1 Micro-USB, max 921600 baud)."""
    if not port_name:
        return False
    clean = port_name.replace("\\\\.\\", "").strip().upper()
    try:
        for p in serial.tools.list_ports.comports():
            if p.device.upper() == clean:
                if getattr(p, "vid", None) == 0x10C4:
                    return True
                hw = (p.hwid or "").upper() + " " + (p.description or "").upper()
                if "10C4" in hw or "CP210" in hw or "SILICON LABS" in hw:
                    return True
    except Exception:
        pass
    return False


def open_serial_port(
    port_name: str,
    baud_rate: int = 2000000,
    timeout: float = 0.06,
    write_timeout: float = 0.35,
):
    """Opens serial port with DTR/RTS configured BEFORE open() so CH340/CH343/CP2102 bridges never pulse EN reset."""
    ser = serial.Serial()
    ser.port = port_name
    ser.baudrate = baud_rate
    ser.timeout = timeout
    ser.write_timeout = write_timeout
    ser.dsrdtr = False
    ser.rtscts = False
    configure_serial_dtr_rts(ser, port_name)
    ser.open()
    return ser


def format_bank_display_name(raw_name: str) -> str:
    """Removes directory path & .bin extension and turns underscores into spaces for UI/Display labels."""
    txt = os.path.basename(str(raw_name or "").strip())
    if not txt:
        return ""
    if txt.lower().endswith(".bin"):
        txt = txt[:-4]
    return txt.replace("_", " ").strip()


def get_device_display_name(port_info: Optional[Dict[str, any]], fallback: str = "") -> str:
    """Returns Bank 1 Display name (without .bin, space-separated), or fallback if Bank 1 is empty."""
    if isinstance(port_info, dict):
        bfiles = port_info.get("bank_files") or []
        if bfiles:
            disp = format_bank_display_name(bfiles[0])
            if disp:
                return disp
    return fallback

def force_takeover_port(port_name: str) -> bool:
    """
    Forcefully interrupts and terminates competing programs locking the serial COM port
    (such as duplicate/orphan MixTrix Composer instances, Arduino Serial Monitor,
    PuTTY, PlatformIO, miniterm, etc.) to guarantee exclusive communication for Trisuka Controller.
    """
    if not port_name:
        return False
    # Never run process-level takeover if another port in THIS process is already actively uploading
    with SerialDeviceScanner._upload_lock:
        other_active = [p for p in SerialDeviceScanner.active_upload_ports if p != port_name]
        if other_active:
            return True

    my_pid = os.getpid()

    # 1. Terminate only pure serial-monitor / conflicting terminal binaries when port is locked
    competing_binaries = [
        "putty.exe", "kitty.exe", "teraterm.exe", "miniterm.exe",
        "mobaxterm.exe", "serialmonitor.exe", "realterm.exe", "hercules.exe"
    ]
    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        # 1. Single fast taskkill call for all competing serial monitor binaries
        tk_cmd = ["taskkill", "/F"]
        for binary in competing_binaries:
            tk_cmd.extend(["/IM", binary])
        try:
            subprocess.run(
                tk_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                creationflags=creation_flags,
            )
        except Exception:
            pass

        # 2. Terminate only duplicate lingering MixTrix Composer / Trisuka Composer processes (exact names, not installers!) + orphan python main.py scripts in ONE PowerShell pass
        try:
            ps_cmd = (
                f"Get-Process -ErrorAction SilentlyContinue | Where-Object {{ "
                f"  ($_.ProcessName -in @('Mixtrix Composer','MixtrixComposer','Trisuka Composer','TrisukaComposer')) -and $_.Id -ne {my_pid} "
                f"}} | Stop-Process -Force -ErrorAction SilentlyContinue; "
                f"Get-Process python*, pythonw* -ErrorAction SilentlyContinue | Where-Object {{ $_.Id -ne {my_pid} }} | ForEach-Object {{ "
                f"  try {{ "
                f"    $c = (Get-CimInstance Win32_Process -Filter \"ProcessId = $($_.Id)\" -ErrorAction SilentlyContinue).CommandLine; "
                f"    if ($c -and ($c -like '*MixTrix Composer*main.py*' -or $c -like '*Trisuka Composer*main.py*')) {{ Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }} "
                f"  }} catch {{}} "
                f"}}; exit 0"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=4.0,
                creationflags=creation_flags,
            )
        except Exception:
            pass

    return True

class SerialDeviceScanner:
    _upload_lock = threading.Lock()
    _port_baud_cache: Dict[str, int] = {}

    @classmethod
    def get_port_baud(cls, port_name: str, default: int = 2000000) -> int:
        if port_name and port_name in cls._port_baud_cache:
            return int(cls._port_baud_cache[port_name])
        if port_name and is_cp210x_bridge(port_name):
            return 921600
        return int(default)
    _port_locks_guard = threading.Lock()
    _port_locks: Dict[str, threading.RLock] = {}
    active_upload_ports: set = set()
    is_uploading: bool = False
    active_upload_port: Optional[str] = None

    @classmethod
    def get_port_lock(cls, port_name: Optional[str]) -> threading.RLock:
        key = str(port_name or "").replace("\\\\.\\", "").strip().upper() or "__DEFAULT__"
        with cls._port_locks_guard:
            lk = cls._port_locks.get(key)
            if lk is None:
                lk = threading.RLock()
                cls._port_locks[key] = lk
            return lk

    @classmethod
    def mark_port_uploading(cls, port_name: Optional[str], active: bool):
        with cls._upload_lock:
            if active and port_name:
                cls.active_upload_ports.add(str(port_name))
            elif port_name:
                cls.active_upload_ports.discard(str(port_name))
            elif not active:
                cls.active_upload_ports.clear()
            cls.is_uploading = bool(cls.active_upload_ports)
            cls.active_upload_port = next(iter(cls.active_upload_ports), None)

    @staticmethod
    def _parse_trzk_common_tokens(tokens: List[str]) -> Dict[str, any]:
        parsed: Dict[str, any] = {
            "battery_pct": None,
            "temp_c": None,
            "fw_version": None,
            "mem_free_mb": None,
            "mem_total_mb": None,
            "sync_channel": 1,
            "standby_mode": None,
            "wifi_hidden": False,
            "bank_led_hidden": False,
            "charging": False,
            "chg_full": False,
            "chip_id": "",
            "bank_files": ["", "", "", ""],
            "sync_role": 0,
            "failover_count": 0,
        }
        for extra in tokens:
            tok = extra.strip()
            tok_u = tok.upper()
            if tok_u.startswith("BAT:"):
                try:
                    b_val = float(tok.split(":", 1)[1].strip().replace("%", ""))
                    if b_val >= 0:
                        parsed["battery_pct"] = max(0, min(100, int(round(b_val))))
                except Exception:
                    pass
            elif tok_u.startswith("TEMP:"):
                try:
                    t_val = float(tok.split(":", 1)[1].strip().replace("C", "").replace("°", ""))
                    if -40.0 <= t_val <= 150.0:
                        parsed["temp_c"] = round(t_val, 1)
                except Exception:
                    pass
            elif tok_u.startswith("FW:"):
                fv = tok.split(":", 1)[1].strip()
                if fv:
                    parsed["fw_version"] = fv
            elif tok_u.startswith("MEM:"):
                try:
                    mem_s = tok.split(":", 1)[1].strip()
                    if "/" in mem_s:
                        f_s, t_s = mem_s.split("/", 1)
                        parsed["mem_free_mb"] = max(0, int(float(f_s)))
                        parsed["mem_total_mb"] = max(0, int(float(t_s)))
                except Exception:
                    pass
            elif tok_u.startswith("CH:"):
                try:
                    ch_v = int(tok.split(":", 1)[1].strip())
                    parsed["sync_channel"] = max(1, min(16, ch_v))
                except Exception:
                    pass
            elif tok_u.startswith("STBY:"):
                parsed["standby_mode"] = (tok.split(":", 1)[1].strip() == "1")
            elif tok_u.startswith("WHIDE:"):
                parsed["wifi_hidden"] = (tok.split(":", 1)[1].strip() == "1")
            elif tok_u.startswith("BLEDHIDE:"):
                parsed["bank_led_hidden"] = (tok.split(":", 1)[1].strip() == "1")
            elif tok_u.startswith("CHG:"):
                parsed["charging"] = (tok.split(":", 1)[1].strip() == "1")
            elif tok_u.startswith("FULL:"):
                parsed["chg_full"] = (tok.split(":", 1)[1].strip() == "1")
            elif tok_u.startswith("ID:"):
                parsed["chip_id"] = tok.split(":", 1)[1].strip().upper()
            elif tok_u.startswith("BFILES:"):
                raw_bf = tok.split(":", 1)[1].strip()
                bf_parts = [os.path.basename(x.strip()) for x in raw_bf.split(",")]
                while len(bf_parts) < 4:
                    bf_parts.append("")
                parsed["bank_files"] = bf_parts[:4]
            elif tok_u.startswith("ROLE:"):
                try:
                    parsed["sync_role"] = max(0, min(2, int(tok.split(":", 1)[1].strip())))
                except Exception:
                    pass
            elif tok_u.startswith("FO:"):
                try:
                    parsed["failover_count"] = max(0, int(tok.split(":", 1)[1].strip()))
                except Exception:
                    pass
        return parsed

    @staticmethod
    def _open_port_candidates(port_name: str, baud_rate: int = 2000000, timeout: float = 0.06, write_timeout: float = 0.35):
        candidates = [port_name]
        if sys.platform == "win32" and port_name.upper().startswith("COM"):
            if not port_name.startswith("\\\\.\\"):
                candidates.append(rf"\\.\{port_name}")
            else:
                candidates.append(port_name.replace("\\\\.\\", ""))
        for p in candidates:
            try:
                ser = open_serial_port(p, baud_rate=baud_rate, timeout=timeout, write_timeout=write_timeout)
                if ser.is_open:
                    return ser
            except Exception:
                pass
        return None

    @staticmethod
    def query_device_info(port_name: str, baud_rate: int = 2000000, timeout: float = 0.70) -> Optional[Dict[str, any]]:
        """
        Sends TRZK_INFO? to port and parses complete TRZK_DEV:...\n response from Mixtrix Controller.
        """
        with SerialDeviceScanner._upload_lock:
            if port_name in SerialDeviceScanner.active_upload_ports or SerialDeviceScanner.is_uploading:
                return None
        ControllerLiveSync.release_global(port_name)
        port_lock = SerialDeviceScanner.get_port_lock(port_name)
        if not port_lock.acquire(timeout=0.35):
            return None
        ser = None
        try:
            cached_b = SerialDeviceScanner._port_baud_cache.get(port_name)
            if cached_b:
                baud_candidates = [int(cached_b)]
            elif is_cp210x_bridge(port_name):
                baud_candidates = [921600, 115200, 2000000]
            elif not is_native_usb_cdc(port_name):
                baud_candidates = [baud_rate, 921600, 115200]
            else:
                baud_candidates = [baud_rate]
            # Deduplicate while preserving order
            baud_candidates = list(dict.fromkeys(baud_candidates))

            for attempt_idx, try_baud in enumerate(baud_candidates):
                if ser is not None:
                    try:
                        ser.close()
                    except Exception:
                        pass
                    ser = None
                ser = SerialDeviceScanner._open_port_candidates(port_name, baud_rate=try_baud, timeout=0.05, write_timeout=0.35)
                if not ser or not ser.is_open:
                    continue

                ser.reset_input_buffer()
                ser.reset_output_buffer()

                def _send_ping():
                    try:
                        ser.write(b"\nTRZK_INFO?\n")
                        ser.flush()
                    except Exception:
                        pass

                _send_ping()
                t_start = time.time()
                this_timeout = max(0.30, float(timeout)) if attempt_idx == 0 else 0.35
                t_end = t_start + this_timeout
                retry_idx = 0
                retry_times = (0.15, 0.38) if attempt_idx == 0 else (0.14,)
                buf = bytearray()
                while time.time() < t_end:
                    elapsed = time.time() - t_start
                    if retry_idx < len(retry_times) and elapsed >= retry_times[retry_idx]:
                        retry_idx += 1
                        _send_ping()
                    n = ser.in_waiting
                    if n > 0:
                        buf.extend(ser.read(n))
                        idx_dev = buf.find(b"TRZK_DEV:")
                        nl_dev = buf.find(b"\n", idx_dev) if idx_dev >= 0 else -1
                        if idx_dev >= 0 and nl_dev != -1:
                            text = buf[idx_dev:nl_dev].decode("utf-8", errors="ignore")
                            for line in text.splitlines():
                                line = line.strip()
                                if line.startswith("TRZK_DEV:"):
                                    payload = line[len("TRZK_DEV:"):].strip()
                                    parts = payload.split("|")
                                    if len(parts) >= 6:
                                        SerialDeviceScanner._port_baud_cache[port_name] = int(try_baud)
                                        dev_type = parts[0]
                                        ssid = parts[1]
                                        total_leds = int(parts[2]) if parts[2].isdigit() else 0
                                        frame_bytes = int(parts[3]) if parts[3].isdigit() else 0
                                        sd_ready = (parts[4] == "1")
                                        counts_str = parts[5].split(",")
                                        bank_counts = [int(c) if c.strip().isdigit() else 0 for c in counts_str]
                                        toks = SerialDeviceScanner._parse_trzk_common_tokens(parts[6:])
                                        return {
                                            "port": port_name,
                                            "dev_type": dev_type,
                                            "ssid": ssid,
                                            "total_leds": total_leds,
                                            "frame_bytes": frame_bytes,
                                            "sd_ready": sd_ready,
                                            "bank_counts": bank_counts,
                                            "bank_files": toks["bank_files"],
                                            "battery_pct": toks["battery_pct"],
                                            "temp_c": toks["temp_c"],
                                            "fw_version": toks["fw_version"],
                                            "mem_free_mb": toks["mem_free_mb"],
                                            "mem_total_mb": toks["mem_total_mb"],
                                            "sd_free_mb": toks["mem_free_mb"],
                                            "sd_total_mb": toks["mem_total_mb"],
                                            "sync_channel": toks["sync_channel"],
                                            "standby_mode": toks["standby_mode"],
                                            "wifi_hidden": toks["wifi_hidden"],
                                            "bank_led_hidden": toks["bank_led_hidden"],
                                            "charging": toks["charging"],
                                            "chg_full": toks["chg_full"],
                                            "chip_id": toks["chip_id"],
                                            "sync_role": toks["sync_role"],
                                            "failover_count": toks["failover_count"],
                                            "baud_rate": try_baud,
                                            "raw_response": line,
                                        }
                    time.sleep(0.001)
        except Exception:
            pass
        finally:
            if ser is not None:
                try:
                    ser.reset_input_buffer()
                    ser.reset_output_buffer()
                except Exception:
                    pass
                try:
                    ser.close()
                except Exception:
                    pass
                time.sleep(0.015)
            port_lock.release()
        return None

    @staticmethod
    def ping_device_telemetry(port_name: str, baud_rate: int = 2000000, timeout: float = 0.28) -> Optional[Dict[str, any]]:
        """
        Lightweight <5ms telemetry query via TRZK_PING (returns BAT/TEMP/MEM/CHG/FULL/CH/STBY/ID).
        Returns None cleanly on older firmware that does not implement TRZK_PING.
        """
        with SerialDeviceScanner._upload_lock:
            if port_name in SerialDeviceScanner.active_upload_ports or SerialDeviceScanner.is_uploading:
                return None
        port_lock = SerialDeviceScanner.get_port_lock(port_name)
        if not port_lock.acquire(timeout=0.20):
            return None
        ser = None
        try:
            eff_baud = SerialDeviceScanner.get_port_baud(port_name, baud_rate)
            ser = SerialDeviceScanner._open_port_candidates(port_name, baud_rate=eff_baud, timeout=0.04, write_timeout=0.25)
            if not ser or not ser.is_open:
                return None
            ser.reset_input_buffer()
            ser.write(b"\nTRZK_PING\n")
            ser.flush()
            t_end = time.time() + max(0.18, float(timeout))
            buf = bytearray()
            while time.time() < t_end:
                n = ser.in_waiting
                if n > 0:
                    buf.extend(ser.read(n))
                    idx_p = buf.find(b"TRZK_PONG:")
                    nl_p = buf.find(b"\n", idx_p) if idx_p >= 0 else -1
                    if idx_p >= 0 and nl_p != -1:
                        line = buf[idx_p:nl_p].decode("utf-8", errors="ignore").strip()
                        payload = line[len("TRZK_PONG:"):].strip()
                        return SerialDeviceScanner._parse_trzk_common_tokens(payload.split("|"))
                time.sleep(0.001)
        except Exception:
            pass
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
                time.sleep(0.01)
            port_lock.release()
        return None

    @classmethod
    def scan_ports(cls, check_trzk_info: bool = True) -> List[Dict[str, any]]:
        """
        Scans all available COM ports in parallel when querying TRZK_INFO? for sub-second discovery.
        Seamlessly supports both physical USB connections on Controller:
        - Port 'USB': Native USB CDC ACM (VID 0x303A)
        - Port 'COM': USB-to-UART Bridge (CH340 / CP2102)
        """
        if cls.is_uploading:
            check_trzk_info = False
        ports = serial.tools.list_ports.comports()
        port_meta = []
        for port in ports:
            port_name = port.device
            desc = port.description or ""
            hwid = port.hwid or ""
            vid = getattr(port, "vid", None)
            is_native = (vid == 0x303A) or any(t in (desc + hwid).upper() for t in ["303A", "USB JTAG", "CDC", "N16R8"])
            is_bridge = (vid in (0x1A86, 0x10C4, 0x0403)) or any(
                tag in (desc + hwid).upper() for tag in ["CH340", "CP210", "UART", "USB-SERIAL"]
            )
            is_esp = is_native or is_bridge or any(
                tag in (desc + hwid).upper() for tag in ["ESP32", "TRISUKA", "USB SERIAL"]
            )
            port_meta.append((port_name, desc, is_native, is_esp))

        info_by_port: Dict[str, Optional[Dict[str, any]]] = {}
        if check_trzk_info and port_meta:
            query_targets = [pm[0] for pm in port_meta if pm[3] or len(port_meta) <= 4]
            if len(query_targets) > 1:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=min(8, len(query_targets))) as pool:
                    futs = {pool.submit(cls.query_device_info, pn, 2000000, 0.70): pn for pn in query_targets}
                    for fut, pn in futs.items():
                        try:
                            info_by_port[pn] = fut.result(timeout=1.1)
                        except Exception:
                            info_by_port[pn] = None
            elif len(query_targets) == 1:
                pn = query_targets[0]
                info_by_port[pn] = cls.query_device_info(pn, timeout=0.70)

        detected = []
        for port_name, desc, is_native, is_esp in port_meta:
            device_info = info_by_port.get(port_name)
            conn_label = "USB Native" if is_native else "USB Bridge"
            if device_info:
                display_name = f"{device_info['ssid']} ({device_info['dev_type']}) on {port_name} [{conn_label}]"
                detected.append({
                    "port": port_name,
                    "description": desc,
                    "is_esp": True,
                    "is_trzk": True,
                    "is_native": is_native,
                    "dev_type": device_info["dev_type"],
                    "ssid": device_info["ssid"],
                    "total_leds": device_info["total_leds"],
                    "frame_bytes": device_info["frame_bytes"],
                    "sd_ready": device_info["sd_ready"],
                    "bank_counts": device_info["bank_counts"],
                    "bank_files": device_info.get("bank_files", ["", "", "", ""]),
                    "battery_pct": device_info.get("battery_pct"),
                    "temp_c": device_info.get("temp_c"),
                    "fw_version": device_info.get("fw_version"),
                    "mem_free_mb": device_info.get("mem_free_mb"),
                    "mem_total_mb": device_info.get("mem_total_mb"),
                    "sd_free_mb": device_info.get("sd_free_mb"),
                    "sd_total_mb": device_info.get("sd_total_mb"),
                    "sync_channel": device_info.get("sync_channel", 1),
                    "standby_mode": device_info.get("standby_mode"),
                    "wifi_hidden": device_info.get("wifi_hidden", False),
                    "bank_led_hidden": device_info.get("bank_led_hidden", False),
                    "charging": device_info.get("charging", False),
                    "chg_full": device_info.get("chg_full", False),
                    "chip_id": device_info.get("chip_id", ""),
                    "display_name": display_name,
                })
            else:
                detected.append({
                    "port": port_name,
                    "description": desc,
                    "is_esp": is_esp,
                    "is_trzk": False,
                    "is_native": is_native,
                    "dev_type": "UNKNOWN",
                    "ssid": desc or port_name,
                    "total_leds": 0,
                    "frame_bytes": 0,
                    "sd_ready": True,
                    "bank_counts": [0, 0, 0, 0],
                    "bank_files": ["", "", "", ""],
                    "battery_pct": None,
                    "temp_c": None,
                    "fw_version": None,
                    "mem_free_mb": None,
                    "mem_total_mb": None,
                    "sd_free_mb": None,
                    "sd_total_mb": None,
                    "sync_channel": 1,
                    "standby_mode": None,
                    "wifi_hidden": False,
                    "charging": False,
                    "chg_full": False,
                    "chip_id": "",
                    "display_name": f"{port_name} - MixTrix Controller ({conn_label})" if is_esp else f"{port_name} - {desc}",
                })

        return detected

class UploadWorker(QThread):
    progress = Signal(int, int, float, float, str) # current_bytes, total_bytes, percent, kbps, status
    finished = Signal(bool, str) # success, message

    CHUNK_SIZE = 65536 # 65536 bytes (64 KB): Ultra High-Speed USB CDC chunk with 16KB sub-writes

    def __init__(
        self,
        port_name: Optional[str],
        target_code: str, # "bank1", "bank2", "bank3", "bank4", "sd", "animasi"
        clip_filename: str, # e.g. "bank1.bin"
        data_bytes: bytes,
        baud_rate: int = 2000000,
        simulate: bool = False,
        frame_bytes: int = 4056
    ):
        super().__init__()
        self.port_name = port_name
        self.target_code = target_code
        self.clip_filename = clip_filename
        self.data_bytes = data_bytes
        self.baud_rate = baud_rate
        self.simulate = simulate
        self.frame_bytes = frame_bytes
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        total_bytes = len(self.data_bytes)
        if total_bytes == 0:
            self.finished.emit(False, "Tidak ada data byte untuk diupload.")
            return

        header_cmd = f"TRZK_UP:{self.target_code}|{self.clip_filename}|{total_bytes}\n".encode("utf-8")
        start_time = time.time()
        sent_bytes = 0

        # Simulation Mode
        if self.simulate or not self.port_name or self.port_name == "SIMULATION":
            chunk_size = self.CHUNK_SIZE
            num_chunks = (total_bytes + chunk_size - 1) // chunk_size
            for chunk_idx in range(num_chunks):
                if self._is_cancelled:
                    self.finished.emit(False, "Render dibatalkan oleh pengguna.")
                    return

                offset = chunk_idx * chunk_size
                chunk_len = min(chunk_size, total_bytes - offset)
                sent_bytes += chunk_len

                elapsed = max(0.001, time.time() - start_time)
                kbps = (sent_bytes / 1024.0) / elapsed
                percent = (sent_bytes / float(total_bytes)) * 100.0
                status = f"Streaming simulasi ke {self.target_code}: {sent_bytes}/{total_bytes} bytes"
                self.progress.emit(sent_bytes, total_bytes, percent, kbps, status)

            time.sleep(0.01)
            self.finished.emit(
                True, 
                f"[SIMULASI] {total_bytes} byte berhasil dirender ke '{self.target_code}' ({self.clip_filename}).\nCatatan: Hubungkan MixTrix Controller fisik pada COM port untuk menyimpan ke Memory fisik."
            )
            return

        # Physical Hardware USB CDC Upload to Controller
        chunk_size = self.CHUNK_SIZE # 65536 bytes (64 KB) per ACK block
        num_chunks = (total_bytes + chunk_size - 1) // chunk_size

        winmm = None
        if sys.platform == "win32":
            try:
                import ctypes
                winmm = ctypes.windll.winmm
                winmm.timeBeginPeriod(1)
            except Exception:
                winmm = None

        try:
            SerialDeviceScanner.mark_port_uploading(self.port_name, True)
            ControllerLiveSync.release_global(self.port_name)

            # Detect USB connection type: Native USB CDC vs USB-to-UART Bridge
            native_cdc = is_native_usb_cdc(self.port_name)

            # Generate candidates for Windows COM port naming
            candidates = []
            if self.port_name:
                candidates.append(self.port_name)
                if sys.platform == "win32" and self.port_name.upper().startswith("COM"):
                    if not self.port_name.startswith("\\\\.\\"):
                        candidates.append(rf"\\.\{self.port_name}")
                    else:
                        candidates.append(self.port_name.replace("\\\\.\\", ""))

            # Baudrate candidates: Primary 2000000, fallback 921600
            baud_candidates = [self.baud_rate]
            if 921600 not in baud_candidates:
                baud_candidates.append(921600)

            # 1. Open COM port directly first; trigger aggressive takeover ONLY if locked/busy
            ser = None
            last_err = ""
            for attempt in range(30):
                if self._is_cancelled:
                    self.finished.emit(False, "Render dibatalkan.")
                    return

                for b_rate in baud_candidates:
                    for p_cand in candidates:
                        try:
                            ser = open_serial_port(p_cand, baud_rate=b_rate, timeout=0.05, write_timeout=5.0)
                            if ser.is_open:
                                self.baud_rate = b_rate
                                break
                        except (serial.SerialException, PermissionError, OSError) as e:
                            last_err = str(e)
                            ser = None
                    if ser and ser.is_open:
                        break
                if ser and ser.is_open:
                    break

                # Trigger forceful process takeover on attempts 0, 2, 5, 12
                if attempt in (0, 2, 5, 12):
                    force_takeover_port(self.port_name)
                time.sleep(0.15)

            if ser is None or not ser.is_open:
                err_detail = f" ({last_err})" if last_err else ""
                self.finished.emit(
                    False, 
                    f"Tidak dapat membuka port {self.port_name}{err_detail}. Port sedang terkunci atau digunakan program lain.\n"
                    f"MixTrix telah mencoba mengambil alih port. Pastikan kabel USB terpasang kuat dan tidak ada Serial Monitor lain yang sedang aktif."
                )
                return

            try:
                # 2. Hardware DTR/RTS Configuration (Native CDC DTR=True; COM UART Bridge DTR=False anti-reset)
                configure_serial_dtr_rts(ser, self.port_name)
                try:
                    ser.set_buffer_size(rx_size=131072, tx_size=131072)
                except Exception:
                    pass

                # Clean port reset & quick capability handshake (determines TRZK_UPZ support vs legacy TRZK_UP)
                ser.write(b"\n")
                ser.flush()
                time.sleep(0.08)
                ser.reset_input_buffer()
                ser.reset_output_buffer()

                supports_upz = False
                supports_bfiles = False
                try:
                    ser.write(b"TRZK_INFO?\n")
                    ser.flush()
                    t_info = time.time()
                    info_buf = bytearray()
                    while time.time() - t_info < 2.5:
                        n_i = ser.in_waiting
                        if n_i > 0:
                            info_buf.extend(ser.read(n_i))
                            idx_i = info_buf.find(b"TRZK_DEV:")
                            if idx_i >= 0 and info_buf.find(b"\n", idx_i) != -1:
                                line_i = info_buf[idx_i:info_buf.find(b"\n", idx_i)]
                                if b"|UPZ" in line_i:
                                    supports_upz = True
                                if b"|BFILES:" in line_i:
                                    supports_bfiles = True
                                break
                        else:
                            time.sleep(0.002)
                except Exception:
                    supports_upz = False
                    supports_bfiles = False
                ser.reset_input_buffer()

                # Backward-compatible 1-bank = 1-file clean for <= v0.1.7 controllers when custom filename differs
                if (not supports_bfiles) and str(self.target_code).lower().startswith("bank"):
                    try:
                        ser.write(f"TRZK_DEL:{self.target_code}\n".encode("utf-8"))
                        ser.flush()
                        t_del = time.time()
                        del_buf = bytearray()
                        while time.time() - t_del < 2.5:
                            nd = ser.in_waiting
                            if nd > 0:
                                del_buf.extend(ser.read(nd))
                                if b"DONE:DEL:" in del_buf or b"ERR:" in del_buf:
                                    break
                            else:
                                time.sleep(0.004)
                        ser.reset_input_buffer()
                    except Exception:
                        pass

                # 3. Deterministic TRZK_UPZ (if firmware advertised |UPZ) or overflow-proof TRZK_UP
                use_upz = False
                wire_bytes_data = self.data_bytes
                active_header_cmd = header_cmd
                if supports_upz:
                    packed_wire = pack_trzk_upz_stream(self.data_bytes, frame_bytes=self.frame_bytes)
                    if len(packed_wire) > 0 and len(packed_wire) < int(total_bytes * 0.90):
                        use_upz = True
                        wire_bytes_data = packed_wire
                        active_header_cmd = f"TRZK_UPZ:{self.target_code}|{self.clip_filename}|{total_bytes}|{len(packed_wire)}\n".encode("utf-8")

                ready_resp = ""
                header_err = ""
                for h_attempt in range(1, 4):
                    if self._is_cancelled:
                        ser.close()
                        self.finished.emit(False, "Render dibatalkan.")
                        return

                    ser.reset_input_buffer()
                    ser.write(active_header_cmd)
                    ser.flush()

                    ready_wait_sec = 6.0  # Safe margin for FAT32 unlink of large 30MB+ .bin files
                    t_ready_start = time.time()
                    ready_buf = bytearray()
                    while time.time() - t_ready_start < ready_wait_sec:
                        if self._is_cancelled:
                            ser.close()
                            self.finished.emit(False, "Render dibatalkan.")
                            return
                        n_wait = ser.in_waiting
                        if n_wait > 0:
                            ready_buf.extend(ser.read(n_wait))
                            if b"READY" in ready_buf:
                                ready_resp = "READY"
                                break
                            elif b"ERR:SD_NOT_READY" in ready_buf:
                                ser.close()
                                self.finished.emit(False, "Gagal: Memory tidak terdeteksi di Controller (ERR:SD_NOT_READY). Pastikan penyimpanan Memory siap dan berformat FAT32.")
                                return
                            elif b"ERR:OPEN_FAIL" in ready_buf:
                                ser.close()
                                self.finished.emit(False, "Gagal: Controller tidak dapat membuka file di Memory (ERR:OPEN_FAIL). Pastikan folder /animasi/ ada di Memory.")
                                return
                            elif b"ERR" in ready_buf:
                                header_err = ready_buf.decode("utf-8", errors="ignore").strip()
                        else:
                            time.sleep(0.002)

                    if ready_resp:
                        break
                    else:
                        ser.write(b"\n")
                        ser.flush()
                        time.sleep(0.05)

                if not ready_resp:
                    ser.close()
                    detail = f" ({header_err})" if header_err else ""
                    self.finished.emit(False, f"MixTrix Controller di {self.port_name} tidak merespon 'READY'{detail}. Header ditolak atau komunikasi terputus.")
                    return

                # 4. Stream chunks of 65536 bytes (64 KB) with pipelined ACK window on dual-core firmware
                wire_total = len(wire_bytes_data)
                num_chunks = (wire_total + chunk_size - 1) // chunk_size
                stream_start_time = time.time()
                rx_line_buf = bytearray()
                acks_received = 0
                done_received = False
                err_msg = ""
                wire_sent = 0
                max_inflight_chunks = 3 if supports_upz else 1

                def _drain_serial_lines() -> None:
                    nonlocal acks_received, done_received, err_msg
                    n_w = ser.in_waiting
                    if n_w > 0:
                        rx_line_buf.extend(ser.read(n_w))
                        while b"\n" in rx_line_buf:
                            line, _, rest = rx_line_buf.partition(b"\n")
                            rx_line_buf[:] = rest
                            line_s = line.strip()
                            if line_s == b"OK":
                                acks_received += 1
                            elif line_s == b"DONE":
                                done_received = True
                            elif line_s.startswith(b"ERR") or b"ERR:" in line_s or b"ERR_" in line_s:
                                err_msg = line_s.decode("utf-8", errors="ignore")

                for chunk_idx in range(num_chunks):
                    if self._is_cancelled:
                        try:
                            ser.write(b"\x03\nTRZK_ABORT\n")
                            ser.flush()
                        except Exception:
                            pass
                        ser.close()
                        self.finished.emit(False, "Render dibatalkan oleh pengguna.")
                        return

                    # Wait only if pipelined in-flight window is full (keeps USB TX busy 100%)
                    t_ack_start = time.time()
                    spin_count = 0
                    while (chunk_idx - acks_received) >= max_inflight_chunks:
                        if self._is_cancelled:
                            ser.close()
                            self.finished.emit(False, "Render dibatalkan oleh pengguna.")
                            return
                        _drain_serial_lines()
                        if err_msg or done_received:
                            break
                        if (chunk_idx - acks_received) < max_inflight_chunks:
                            break
                        if time.time() - t_ack_start >= 12.0:
                            break
                        spin_count += 1
                        if spin_count > 120:
                            time.sleep(0.0005)

                    if err_msg or ((chunk_idx - acks_received) >= max_inflight_chunks and not done_received):
                        ser.close()
                        if err_msg:
                            self.finished.emit(False, f"Controller melaporkan kesalahan pada chunk {chunk_idx + 1}/{num_chunks}: {err_msg}")
                        else:
                            self.finished.emit(False, f"Timeout menunggu konfirmasi 'OK' dari controller pada chunk {chunk_idx + 1}/{num_chunks}.")
                        return

                    offset = chunk_idx * chunk_size
                    chunk = wire_bytes_data[offset : offset + chunk_size]

                    # Kirim langsung full 64KB chunk untuk kecepatan maksimal USB-CDC / HWCDC
                    ser.write(chunk)
                    _drain_serial_lines()
                    if err_msg:
                        ser.close()
                        self.finished.emit(False, f"Controller melaporkan kesalahan pada chunk {chunk_idx + 1}/{num_chunks}: {err_msg}")
                        return

                    # For legacy firmware (depth=1), wait for ACK right after chunk before reporting 100% / next chunk
                    if max_inflight_chunks == 1:
                        t_ack_start = time.time()
                        spin_count = 0
                        while acks_received < (chunk_idx + 1) and not done_received and not err_msg:
                            if self._is_cancelled:
                                ser.close()
                                self.finished.emit(False, "Render dibatalkan oleh pengguna.")
                                return
                            _drain_serial_lines()
                            if acks_received >= (chunk_idx + 1) or done_received or err_msg:
                                break
                            if time.time() - t_ack_start >= 12.0:
                                break
                            spin_count += 1
                            if spin_count > 120:
                                time.sleep(0.0005)
                        if err_msg or (acks_received < (chunk_idx + 1) and not done_received):
                            ser.close()
                            if err_msg:
                                self.finished.emit(False, f"Controller melaporkan kesalahan pada chunk {chunk_idx + 1}/{num_chunks}: {err_msg}")
                            else:
                                self.finished.emit(False, f"Timeout menunggu konfirmasi 'OK' dari controller pada chunk {chunk_idx + 1}/{num_chunks}.")
                            return

                    wire_sent += len(chunk)
                    sent_bytes = int(round((wire_sent / float(max(1, wire_total))) * total_bytes))
                    elapsed = max(0.001, time.time() - stream_start_time)
                    kbps = (sent_bytes / 1024.0) / elapsed
                    percent = (wire_sent / float(max(1, wire_total))) * 100.0
                    turbo_tag = f" [TURBO {total_bytes / max(1, wire_total):.1f}x]" if use_upz else ""
                    status = f"Streaming ke Memory ({self.target_code}){turbo_tag}: {sent_bytes}/{total_bytes} bytes"
                    self.progress.emit(sent_bytes, total_bytes, percent, kbps, status)

                # 5. Wait for remaining pipelined 'OK' ACKs and final 'DONE' confirmation from Controller
                if not done_received and not err_msg:
                    t_done_start = time.time()
                    while time.time() - t_done_start < 30.0:
                        if self._is_cancelled:
                            ser.close()
                            self.finished.emit(False, "Render dibatalkan.")
                            return
                        _drain_serial_lines()
                        if done_received:
                            break
                        elif err_msg:
                            if "INCOMPLETE" in err_msg:
                                err_msg = "Data yang diterima Controller tidak lengkap (ERR:INCOMPLETE)."
                            else:
                                err_msg = f"Controller melaporkan error saat menyimpan: {err_msg}"
                            break
                        else:
                            time.sleep(0.001)

                ser.close()

                if not done_received:
                    fail_reason = err_msg if err_msg else "Controller tidak mengirim konfirmasi 'DONE' (File tidak tersimpan di Memory)."
                    self.finished.emit(False, f"Gagal: {fail_reason}")
                    return

                self.finished.emit(
                    True, 
                    f"Sukses! {total_bytes} byte berhasil tersimpan di Memory: /animasi/{self.target_code}/{self.clip_filename}."
                )

            except Exception as e:
                try:
                    if ser and ser.is_open:
                        ser.close()
                except Exception:
                    pass
                self.finished.emit(False, f"Kesalahan Serial CDC: {str(e)}")

        finally:
            if winmm is not None:
                try:
                    winmm.timeEndPeriod(1)
                except Exception:
                    pass
            SerialDeviceScanner.mark_port_uploading(self.port_name, False)

    @staticmethod
    def clear_bank(
        port_name: Optional[str],
        target_code: str,
        baud_rate: int = 2000000,
        simulate: bool = False
    ) -> Tuple[bool, str]:
        """
        Sends command to clear/delete files inside target bank on ESP32-S3 (TRZK_DEL:<target_code>\n).
        """
        if SerialDeviceScanner.is_uploading:
            return False, "Sedang berlangsung proses upload ke chip. Harap tunggu hingga selesai."

        if simulate or not port_name or port_name == "SIMULATION":
            time.sleep(0.05)
            return True, f"Bank '{target_code}' berhasil dikosongkan (Simulasi)."

        ControllerLiveSync.release_global(port_name)
        try:
            with open_serial_port(port_name, baud_rate=baud_rate, timeout=3.0, write_timeout=1.5) as ser:
                ser.reset_input_buffer()
                ser.reset_output_buffer()
                cmd = f"TRZK_DEL:{target_code}\n".encode("utf-8")
                ser.write(cmd)
                ser.flush()
                time.sleep(0.1)
                resp = ser.readline().decode("utf-8", errors="ignore").strip()
                if "OK" in resp.upper() or "DONE" in resp.upper() or "DEL" in resp.upper():
                    return True, f"Bank '{target_code}' berhasil dikosongkan."
                else:
                    return True, f"Perintah hapus terkirim ke '{target_code}' (Balasan: {resp or 'OK'})."
        except Exception as e:
            return False, f"Gagal menghapus bank lewat Serial: {str(e)}"

    @staticmethod
    def play_bank(
        port_name: Optional[str],
        target_code: str,
        baud_rate: int = 2000000,
        simulate: bool = False,
        time_sec: float = 0.0,
        state: int = 1,
    ) -> Tuple[bool, str]:
        """
        Sends command to play/sync material from target bank on ESP32-S3
        (TRZK_PLAY:<target_code>|<ms>|<state>\n).
        """
        if SerialDeviceScanner.is_uploading:
            return False, "Sedang berlangsung proses upload ke chip. Harap tunggu hingga selesai."

        if simulate or not port_name or port_name == "SIMULATION":
            return True, f"Memutar materi dari '{target_code}' pada {time_sec:.2f}s (Simulasi)."

        try:
            sync_mgr = ControllerLiveSync.instance()
            sync_mgr.set_enabled(True, port=port_name, bank_code=target_code, baud_rate=baud_rate)
            sync_mgr.sync(time_sec=time_sec, is_playing=(state == 1), state_override=state, force_play_cmd=True)
            return True, f"Live Sync '{target_code}' aktif @ {time_sec:.2f}s"
        except Exception as e:
            return False, f"Gagal mengirim perintah putar bank: {str(e)}"


class ControllerLiveSync:
    """
    Ultra-lightweight persistent serial controller sync engine.
    - Runs all serial I/O on a single background daemon thread (0.0 ms UI blocking).
    - Coalesces rapid timeline scrubbing updates to the latest frame position (~30 Hz cap).
    - Automatically releases the COM port immediately whenever USB upload or scan runs.
    """

    _singleton: Optional["ControllerLiveSync"] = None
    _singleton_lock = threading.Lock()

    def __init__(self, baud_rate: int = 2000000, min_seek_interval_sec: float = 0.032):
        self.baud_rate = baud_rate
        self.min_seek_interval_sec = min_seek_interval_sec
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._port_name: Optional[str] = None
        self._bank_code: str = "bank1"
        self._enabled: bool = False
        self._ser: Optional[serial.Serial] = None
        self._extra_targets: Dict[str, str] = {}   # {port_name: target_code} for Test Sync All multi-unit fanout
        self._extra_sers: Dict[str, serial.Serial] = {}
        self._pending_cmd: Optional[Tuple[str, str, int, int]] = None  # (prefix, target, ms, state)
        self._last_sent_wall: float = 0.0
        self._fresh_open: bool = False
        self._feedback_cb = None
        self._stop_worker: bool = False
        self._thread: Optional[threading.Thread] = None

    def set_feedback_callback(self, callback):
        with self._lock:
            self._feedback_cb = callback

    def _emit_feedback(self, level: str, msg: str):
        with self._lock:
            cb = self._feedback_cb
        if cb:
            try:
                cb(level, msg)
            except Exception:
                pass

    @classmethod
    def instance(cls) -> "ControllerLiveSync":
        with cls._singleton_lock:
            if cls._singleton is None:
                cls._singleton = cls()
            return cls._singleton

    @classmethod
    def release_global(cls, port_name: Optional[str] = None):
        inst = cls._singleton
        if inst is not None:
            inst.release_port(port_name)

    def _ensure_thread_locked(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop_worker = False
            self._thread = threading.Thread(target=self._worker_loop, daemon=True)
            self._thread.start()

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def bank_code(self) -> str:
        with self._lock:
            return self._bank_code

    def set_enabled(
        self,
        enabled: bool,
        port: Optional[str] = None,
        bank_code: Optional[str] = None,
        baud_rate: Optional[int] = None,
    ):
        with self._lock:
            self._enabled = bool(enabled)
            if port is not None:
                if self._port_name and port != self._port_name:
                    self._close_serial_locked()
                self._port_name = port
            if bank_code is not None:
                self._bank_code = bank_code
            if baud_rate is not None:
                self.baud_rate = baud_rate
            if self._enabled:
                self._ensure_thread_locked()
            else:
                # Clear queued commands when turned off
                self._pending_cmd = None
            self._wake.set()

    def set_bank_code(self, bank_code: str):
        with self._lock:
            self._bank_code = bank_code

    def set_multi_targets(self, targets: Optional[Dict[str, str]]):
        """Sets `{port: bank_code}` map for simultaneous USB Test Sync All across multiple controllers."""
        with self._lock:
            clean = {str(p): str(b) for p, b in (targets or {}).items() if p and b}
            for dead_p in list(self._extra_sers.keys()):
                if dead_p not in clean:
                    try:
                        self._extra_sers[dead_p].close()
                    except Exception:
                        pass
                    self._extra_sers.pop(dead_p, None)
            self._extra_targets = clean

    def sync_all_ports_once(self, targets: Dict[str, str], time_sec: float, is_playing: bool, state_override: Optional[int] = None) -> Tuple[bool, str]:
        """Opens (if needed) and broadcasts TRZK_PLAY across all mapped USB controller ports simultaneously."""
        if not SERIAL_AVAILABLE:
            return False, "Modul pyserial tidak tersedia."
        if SerialDeviceScanner.is_uploading:
            return False, "Sedang ada transfer USB berjalan."
        clean = {str(p): str(b) for p, b in (targets or {}).items() if p and b and p != "SIMULATION"}
        if not clean:
            return True, "Test Sync simulasi aktif."
        items = list(clean.items())
        first_p, first_b = items[0]
        extra = {p: b for p, b in items[1:]}
        self.set_multi_targets(extra)
        self.set_enabled(state_override != 2 and is_playing, port=first_p, bank_code=first_b)
        self.sync(time_sec=time_sec, is_playing=is_playing, force_play_cmd=True, state_override=state_override, target_code=first_b)
        return True, f"Sync command dikirim ke {len(items)} controller sekaligus!"

    def sync(
        self,
        time_sec: float,
        is_playing: bool,
        force_play_cmd: bool = False,
        state_override: Optional[int] = None,
        target_code: Optional[str] = None,
    ):
        """Queues a non-blocking timeline position sync command (~0.005 ms on UI thread)."""
        ms = max(0, int(round(max(0.0, float(time_sec)) * 1000.0)))
        state = int(state_override) if state_override is not None else (1 if is_playing else 0)
        prefix = "TRZK_PLAY" if (force_play_cmd or state == 2) else "TRZK_SEEK"
        with self._lock:
            if not self._enabled and state != 2:
                return
            if not self._port_name and not self._extra_targets:
                return
            if SerialDeviceScanner.is_uploading:
                return
            self._ensure_thread_locked()
            tgt = target_code or self._bank_code
            self._pending_cmd = (prefix, tgt, ms, state)
            self._wake.set()

    def stop_playback(self, release_after: bool = False):
        with self._lock:
            port = self._port_name
            tgt = self._bank_code
            self._pending_cmd = None
            self._enabled = False
        if port and not SerialDeviceScanner.is_uploading:
            with self._lock:
                self._ensure_thread_locked()
                self._pending_cmd = ("TRZK_PLAY", tgt, 0, 2)
                self._wake.set()
            if release_after:
                time.sleep(0.03)
                self.release_port(port)

    def release_port(self, port_name: Optional[str] = None):
        """Synchronously closes the persistent serial port(s) so uploads/scans get immediate access."""
        with self._lock:
            if port_name:
                up_p = port_name.upper()
                for ep in list(self._extra_sers.keys()):
                    if ep.upper() == up_p:
                        try:
                            self._extra_sers[ep].close()
                        except Exception:
                            pass
                        self._extra_sers.pop(ep, None)
                if self._port_name and up_p != self._port_name.upper():
                    return
            self._pending_cmd = None
            self._close_serial_locked()

    def _close_serial_locked(self):
        ser = self._ser
        self._ser = None
        self._fresh_open = False
        if ser is not None:
            try:
                if ser.is_open:
                    ser.close()
            except Exception:
                pass
        for ep, eser in list(self._extra_sers.items()):
            try:
                if eser is not None and eser.is_open:
                    eser.close()
            except Exception:
                pass
        self._extra_sers.clear()

    def _open_serial_locked(self, port_name: str, baud_rate: int) -> Optional[serial.Serial]:
        if SerialDeviceScanner.is_uploading:
            return None
        candidates = [port_name]
        if sys.platform == "win32" and port_name.upper().startswith("COM"):
            if not port_name.startswith("\\\\.\\"):
                candidates.append(rf"\\.\{port_name}")
            else:
                candidates.append(port_name.replace("\\\\.\\", ""))

        baud_candidates = [baud_rate] if baud_rate == 921600 else [baud_rate, 921600]
        for b in baud_candidates:
            for cand in candidates:
                try:
                    ser = open_serial_port(cand, baud_rate=b, timeout=0.05, write_timeout=0.10)
                    if ser.is_open:
                        try:
                            ser.reset_input_buffer()
                            ser.reset_output_buffer()
                        except Exception:
                            pass
                        self._ser = ser
                        self._fresh_open = True
                        return ser
                except Exception:
                    self._ser = None
        return None

    def _worker_loop(self):
        while not self._stop_worker:
            self._wake.wait(timeout=0.5)
            self._wake.clear()

            if SerialDeviceScanner.is_uploading:
                with self._lock:
                    self._close_serial_locked()
                time.sleep(0.05)
                continue

            while True:
                with self._lock:
                    cmd_item = self._pending_cmd
                    if cmd_item is None:
                        break
                    prefix, tgt, ms, state = cmd_item
                    now = time.perf_counter()
                    # Rate-limit pure seek scrubbing to ~30 Hz; TRZK_PLAY sends immediately
                    if prefix == "TRZK_SEEK" and (now - self._last_sent_wall) < self.min_seek_interval_sec:
                        wait_left = self.min_seek_interval_sec - (now - self._last_sent_wall)
                        break_to_sleep = wait_left
                    else:
                        break_to_sleep = 0.0
                        self._pending_cmd = None
                    port_name = self._port_name
                    baud = self.baud_rate

                if break_to_sleep > 0.0:
                    time.sleep(min(0.02, break_to_sleep))
                    continue

                if not port_name or SerialDeviceScanner.is_uploading:
                    break

                ser = None
                opened_ok = False
                for attempt in range(3):
                    with self._lock:
                        if SerialDeviceScanner.is_uploading:
                            self._close_serial_locked()
                            ser = None
                            break
                        ser = self._ser
                        if ser is None or not ser.is_open:
                            ser = self._open_serial_locked(port_name, baud)
                        if ser is not None and ser.is_open:
                            opened_ok = True
                            break
                    if attempt < 2:
                        time.sleep(0.04)

                if not opened_ok or ser is None:
                    if prefix == "TRZK_PLAY" and state != 2:
                        self._emit_feedback("error", f"Gagal membuka port {port_name} untuk Play Bank.")
                    continue

                reply_msg = None
                try:
                    with self._lock:
                        if self._fresh_open:
                            self._fresh_open = False
                            payload = f"\n{prefix}:{tgt}|{ms}|{state}\n".encode("utf-8")
                        else:
                            payload = f"{prefix}:{tgt}|{ms}|{state}\n".encode("utf-8")
                        if ser.in_waiting > 512:
                            ser.reset_input_buffer()
                        ser.write(payload)
                        ser.flush()
                        self._last_sent_wall = time.perf_counter()
                        extra_snap = list(self._extra_targets.items())

                        # Read firmware acknowledgement for TRZK_PLAY commands (e.g. OK vs ERR:EMPTY)
                        if prefix == "TRZK_PLAY" and state != 2:
                            t_end = time.perf_counter() + 0.22
                            buf = bytearray()
                            while time.perf_counter() < t_end:
                                n = ser.in_waiting
                                if n > 0:
                                    buf.extend(ser.read(n))
                                    if b"\n" in buf:
                                        break
                                time.sleep(0.005)
                            if buf:
                                txt = buf.decode("utf-8", errors="ignore").strip()
                                for line in txt.splitlines():
                                    s = line.strip()
                                    if s:
                                        reply_msg = s
                    for ex_port, ex_tgt in extra_snap:
                        if SerialDeviceScanner.is_uploading:
                            break
                        try:
                            with self._lock:
                                eser = self._extra_sers.get(ex_port)
                                if eser is None or not eser.is_open:
                                    eser = open_serial_port(ex_port, baud_rate=baud, timeout=0.05, write_timeout=0.10)
                                    self._extra_sers[ex_port] = eser
                                    ex_cmd = f"\n{prefix}:{ex_tgt}|{ms}|{state}\n".encode("utf-8")
                                else:
                                    ex_cmd = f"{prefix}:{ex_tgt}|{ms}|{state}\n".encode("utf-8")
                                if eser.in_waiting > 512:
                                    eser.reset_input_buffer()
                                eser.write(ex_cmd)
                                eser.flush()
                        except Exception:
                            with self._lock:
                                dead = self._extra_sers.pop(ex_port, None)
                                if dead is not None:
                                    try:
                                        dead.close()
                                    except Exception:
                                        pass
                except Exception as exc:
                    with self._lock:
                        self._close_serial_locked()
                    if prefix == "TRZK_PLAY" and state != 2:
                        self._emit_feedback("error", f"Koneksi serial {port_name} terputus: {exc}")

                if reply_msg:
                    up = reply_msg.upper()
                    if "ERR:EMPTY" in up:
                        self._emit_feedback("error", f"ERR:EMPTY|{tgt}")
                    elif "ERR:" in up:
                        self._emit_feedback("error", f"Controller menolak Play Bank ({reply_msg})")
                # Check if newer scrub arrived while writing
                continue


def set_device_sync_role(port_name: str, role_mode: int, baudrate: int = 2000000) -> Tuple[bool, str]:
    """Sets MixTrix Wireless Sync Role: 0=Auto-Master Failover (<300ms), 1=Force Master, 2=Force Slave."""
    rm = max(0, min(2, int(role_mode)))
    role_names = {0: "Auto-Master Failover (<300ms)", 1: "Force Master", 2: "Force Slave"}
    if not port_name or port_name == "SIMULATION":
        return True, f"Sync Role diatur ke {role_names[rm]} (Simulasi)."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)
    ser = None
    try:
        eff_baud = SerialDeviceScanner.get_port_baud(port_name, baudrate)
        ser = open_serial_port(port_name, baud_rate=eff_baud, timeout=0.6, write_timeout=1.5)
        time.sleep(0.05)
        ser.reset_input_buffer()
        ser.write(f"TRZK_SET_ROLE:{rm}\n".encode("utf-8"))
        ser.flush()
        t_end = time.time() + 1.5
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                for line in buf.decode("utf-8", errors="ignore").splitlines():
                    if line.strip().startswith("TRZK_ROLE_OK:"):
                        return True, f"Sync Role device diatur ke {role_names[rm]}."
            time.sleep(0.015)
        return False, "Controller tidak merespon TRZK_SET_ROLE (perlu Firmware v0.2.4+)."
    except Exception as e:
        return False, f"Gagal ubah Sync Role di {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


def set_device_channel(port_name: str, channel: int, baudrate: int = 2000000) -> Tuple[bool, str]:
    """Sets MixTrix Sync Channel (1..16) via TRZK_SET_CH:<ch> so different performance stages at a venue never cross-talk."""
    ch = max(1, min(16, int(channel)))
    if not port_name or port_name == "SIMULATION":
        return True, f"Channel Sync diatur ke CH {ch} (Simulasi)."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)
    ser = None
    try:
        eff_baud = SerialDeviceScanner.get_port_baud(port_name, baudrate)
        ser = open_serial_port(port_name, baud_rate=eff_baud, timeout=0.6, write_timeout=1.5)
        time.sleep(0.05)
        ser.reset_input_buffer()
        ser.write(f"TRZK_SET_CH:{ch}\n".encode("utf-8"))
        ser.flush()
        t_end = time.time() + 1.5
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                for line in buf.decode("utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    if s.startswith("TRZK_CH_OK:"):
                        return True, f"Sync Channel device berhasil diubah ke CH {ch}."
                    if s.startswith("TRZK_CH_ERR:"):
                        return False, s.split(":", 1)[1].strip()
            time.sleep(0.015)
        return False, "Controller tidak merespon TRZK_SET_CH (perlu Firmware v0.1.7+)."
    except Exception as e:
        return False, f"Gagal ubah channel di {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


def blink_identify_device(port_name: str, baudrate: int = 2000000) -> Tuple[bool, str]:
    """Pulses white/cyan Identify blink on physical unit LEDs (TRZK_BLINK) even during deep-off standby."""
    if not port_name or port_name == "SIMULATION":
        return True, "Identify LED aktif (Simulasi)."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)
    ser = None
    try:
        eff_baud = SerialDeviceScanner.get_port_baud(port_name, baudrate)
        ser = open_serial_port(port_name, baud_rate=eff_baud, timeout=0.5, write_timeout=1.0)
        time.sleep(0.04)
        ser.reset_input_buffer()
        ser.write(b"TRZK_BLINK\n")
        ser.flush()
        t_end = time.time() + 1.0
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                if b"TRZK_BLINK_OK" in buf or b"OK" in buf:
                    return True, f"Unit pada {port_name} berkedip putih-cyan!"
            time.sleep(0.015)
        return True, f"Sinyal Identify dikirim ke {port_name}."
    except Exception as e:
        return False, f"Gagal mengirim Identify ke {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


def set_device_ssid(port_name: str, new_ssid: str, baudrate: int = 115200) -> Tuple[bool, str]:
    """
    Sends TRZK_SET_SSID:<new_ssid> to the connected controller over USB Serial
    so both the Device Name and WiFi AP SSID are updated and saved to NVS.
    """
    clean_ssid = (new_ssid or "").strip()
    if not (1 <= len(clean_ssid) <= 24):
        return False, "Nama device / SSID harus antara 1 sampai 24 karakter."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)

    ser = None
    try:
        ser = serial.Serial()
        ser.port = port_name
        ser.baudrate = baudrate
        ser.timeout = 1.0
        ser.write_timeout = 2.0
        ser.dtr = False
        ser.rts = False
        ser.open()
        time.sleep(0.08)
        ser.reset_input_buffer()
        ser.write(f"TRZK_SET_SSID:{clean_ssid}\n".encode("utf-8"))
        ser.flush()

        t_end = time.time() + 2.5
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                txt = buf.decode("utf-8", errors="ignore")
                for line in txt.splitlines():
                    s = line.strip()
                    if s.startswith("TRZK_SSID_OK:"):
                        updated = s.split(":", 1)[1].strip()
                        return True, f"Nama device & WiFi SSID berhasil diubah menjadi '{updated}'. Controller sedang restart..."
                    if s.startswith("TRZK_SSID_ERR:"):
                        return False, s.split(":", 1)[1].strip()
            time.sleep(0.02)

        return False, "Controller tidak merespon perintah ubah SSID. Pastikan firmware controller sudah versi terbaru."
    except Exception as e:
        return False, f"Gagal terhubung ke {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


def set_device_wifi_password(port_name: str, new_password: str, baudrate: int = 2000000) -> Tuple[bool, str]:
    """Sets WiFi AP WPA2 password (8..32 ASCII chars) on controller via TRZK_SET_PASS:<pass>."""
    pwd = str(new_password or "")
    if not (8 <= len(pwd) <= 32) or "|" in pwd or any(ord(ch) < 32 or ord(ch) > 126 for ch in pwd):
        return False, "Password WiFi harus 8–32 karakter ASCII standar (tanpa karakter '|')."
    if not port_name or port_name == "SIMULATION":
        return True, "Password WiFi controller diperbarui (Simulasi)."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)
    ser = None
    try:
        eff_baud = SerialDeviceScanner.get_port_baud(port_name, baudrate)
        ser = open_serial_port(port_name, baud_rate=eff_baud, timeout=0.6, write_timeout=1.5)
        time.sleep(0.05)
        ser.reset_input_buffer()
        ser.write(f"TRZK_SET_PASS:{pwd}\n".encode("utf-8"))
        ser.flush()
        t_end = time.time() + 2.0
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                for line in buf.decode("utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    if s == "TRZK_PASS_OK":
                        return True, "Password WiFi controller berhasil diubah & disimpan ke Memory internal."
                    if s.startswith("TRZK_PASS_ERR:"):
                        return False, s.split(":", 1)[1].strip()
            time.sleep(0.015)
        return False, "Controller tidak merespon TRZK_SET_PASS (perlu Firmware v0.1.8+)."
    except Exception as e:
        return False, f"Gagal ubah password WiFi di {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


def set_device_wifi_hidden(port_name: str, hidden: bool, baudrate: int = 2000000) -> Tuple[bool, str]:
    """Toggles persistent Hidden SSID mode on controller via TRZK_SET_WHIDE:<0|1>."""
    req_val = 1 if hidden else 0
    if not port_name or port_name == "SIMULATION":
        st = "disembunyikan (Hidden)" if hidden else "ditampilkan (Visible)"
        return True, f"WiFi SSID controller {st} (Simulasi)."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)
    ser = None
    try:
        eff_baud = SerialDeviceScanner.get_port_baud(port_name, baudrate)
        ser = open_serial_port(port_name, baud_rate=eff_baud, timeout=0.6, write_timeout=1.5)
        time.sleep(0.05)
        ser.reset_input_buffer()
        ser.write(f"TRZK_SET_WHIDE:{req_val}\n".encode("utf-8"))
        ser.flush()
        t_end = time.time() + 2.0
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                for line in buf.decode("utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    if s.startswith("TRZK_WHIDE_OK:"):
                        is_h = (s.split(":", 1)[1].strip() == "1")
                        st = "disembunyikan (Hidden)" if is_h else "ditampilkan (Visible)"
                        return True, f"Mode WiFi SSID controller kini {st}."
            time.sleep(0.015)
        return False, "Controller tidak merespon TRZK_SET_WHIDE (perlu Firmware v0.1.8+)."
    except Exception as e:
        return False, f"Gagal atur Hide WiFi di {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass


def set_device_bank_led_hidden(port_name: str, hidden: bool, baudrate: int = 2000000) -> Tuple[bool, str]:
    """Toggles persistent Hide LED Selection Bank (P1 bank indicator LEDs off while Display stays on) via TRZK_SET_BLEDHIDE:<0|1>."""
    req_val = 1 if hidden else 0
    if not port_name or port_name == "SIMULATION":
        st = "disembunyikan (Hide ON)" if hidden else "ditampilkan (Hide OFF)"
        return True, f"Indikator LED Pilih Bank {st} (Simulasi)."
    if not SERIAL_AVAILABLE:
        return False, "Modul pyserial tidak tersedia."
    ControllerLiveSync.release_global(port_name)
    port_lock = SerialDeviceScanner.get_port_lock(port_name)
    acquired = port_lock.acquire(timeout=0.6)
    ser = None
    try:
        ser = SerialDeviceScanner._open_port_candidates(port_name, baud_rate=baudrate, timeout=0.25, write_timeout=1.0)
        if not ser or not ser.is_open:
            return False, f"Gagal membuka port USB {port_name}."
        time.sleep(0.03)
        ser.reset_input_buffer()
        ser.write(f"TRZK_SET_BLEDHIDE:{req_val}\n".encode("utf-8"))
        ser.flush()
        t_end = time.time() + 1.8
        buf = bytearray()
        while time.time() < t_end:
            n = ser.in_waiting
            if n > 0:
                buf.extend(ser.read(n))
                for line in buf.decode("utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    if s.startswith("TRZK_BLEDHIDE_OK:"):
                        is_h = (s.split(":", 1)[1].strip() == "1")
                        st = "disembunyikan (Hide ON)" if is_h else "ditampilkan (Hide OFF)"
                        return True, f"LED Selection Bank P1 kini {st}."
            time.sleep(0.012)
        return False, "Controller tidak merespon TRZK_SET_BLEDHIDE (perlu Firmware v0.2.4+)."
    except Exception as e:
        return False, f"Gagal atur Hide LED Bank di {port_name}: {e}"
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
        if acquired:
            port_lock.release()


class FirmwareUpgradeWorker(QThread):
    """
    Background worker that streams a .mtfw/.bin firmware image to the controller
    over USB Serial (TRZK_FW_UP:) with automatic fallback to ROM Bootloader
    flashing on COM (CH340/CP2102) or unresponsive/[UNKNOWN] USB ports.
    """
    progress = Signal(int, str)
    upgrade_finished = Signal(bool, str)

    def __init__(self, port_name: str, bin_path: str, baudrate: int = 2000000, parent=None, force_bootloader: bool = False):
        super().__init__(parent)
        self.port_name = port_name
        self.bin_path = bin_path
        self.baudrate = SerialDeviceScanner.get_port_baud(port_name, baudrate)
        self.force_bootloader = bool(force_bootloader)

    def _flash_via_esptool_bootloader(self, fw_data: bytes, port_name: str) -> Tuple[bool, str]:
        """Flashes decrypted app binary at 0x10000 + resets otadata (0xE000) via ESP32-S3 ROM Bootloader."""
        try:
            import esptool.cmds as esp_cmds
            from esptool.logger import EsptoolLogger
            from esp_pylib.logger import EspLog
        except Exception as e:
            return False, f"Modul MixTrix Recovery tidak tersedia: {e}"

        try:
            self.progress.emit(6, "Mendekripsi & memverifikasi paket firmware (.mtfw)...")
            dec_fw = extract_mtfw_for_esptool(fw_data)
        except Exception as e:
            return False, f"Verifikasi paket firmware gagal: {e}"

        is_native = is_native_usb_cdc(port_name)
        worker_ref = self

        class _GuiEsptoolLogger(EsptoolLogger):
            def print(self, *args, **kwargs):
                pass

            def note(self, message: str):
                pass

            def warn(self, *args, suggestion=None):
                pass

            def err(self, *args, suggestion=None):
                pass

            def debug(self, *args):
                pass

            def hint(self, *args):
                pass

            def stage(self, finish: bool = False):
                self._stage_active = False

            def progress_bar(self, cur_iter: int, total_iters: int, prefix: str = "", suffix: str = "", bar_length: int = 30):
                if total_iters > 0:
                    ratio = max(0.0, min(1.0, float(cur_iter) / float(total_iters)))
                    pct = 18 + int(round(ratio * 76.0))
                    worker_ref.progress.emit(pct, f"MixTrix Recovery Flashing via {port_name}... {int(round(ratio * 100))}%")

            def set_verbosity(self, mode):
                pass

            def set_logger(self, new_logger):
                pass

            def die(self, message: str, *args, **kwargs):
                raise RuntimeError(str(message))

        prev_esp_log = EspLog.instance
        prev_tool_log = getattr(EsptoolLogger, "instance", None)
        gui_logger = _GuiEsptoolLogger()
        EspLog.instance = gui_logger
        EsptoolLogger.instance = gui_logger
        baud_try = [921600, 460800] if is_native else [460800, 115200]
        connect_modes = ["usb-reset", "default-reset", "no-reset"] if is_native else ["default-reset", "no-reset"]
        last_err = ""
        esp = None

        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                for cm in connect_modes:
                    for b_rate in baud_try:
                        esp = None
                        try:
                            self.progress.emit(10, f"Masuk MixTrix Recovery Mode di {port_name} ({cm})...")
                            esp = esp_cmds.detect_chip(
                                port=port_name,
                                baud=115200,
                                connect_mode=cm,
                                trace_enabled=False,
                                connect_attempts=7,
                            )
                            chip_name = str(getattr(esp, "CHIP_NAME", "") or "").upper()
                            if "ESP32" not in chip_name:
                                raise RuntimeError(f"Chip terdeteksi '{chip_name}', bukan MixTrix Hardware yang valid.")

                            self.progress.emit(14, "Menyiapkan MixTrix Flasher Engine...")
                            esp = esp_cmds.run_stub(esp)
                            if b_rate != 115200:
                                try:
                                    esp.change_baud(b_rate)
                                except Exception:
                                    pass
                            esp_cmds.attach_flash(esp)

                            self.progress.emit(18, f"Menulis Firmware ke Memori ({len(dec_fw) / 1024:.0f} KB @ {b_rate} baud)...")
                            otadata_blank = b"\xff" * 0x2000
                            esp_cmds.write_flash(
                                esp,
                                addr_data=[(0xE000, otadata_blank), (0x10000, dec_fw)],
                                flash_freq="keep",
                                flash_mode="keep",
                                flash_size="keep",
                                compress=True,
                                no_progress=False,
                            )
                            self.progress.emit(97, "Restart controller ke firmware baru...")
                            try:
                                esp_cmds.reset_chip(esp, reset_mode="hard-reset")
                            except Exception:
                                pass
                            self.progress.emit(100, "Upgrade Firmware via Recovery Mode Berhasil! Controller restart...")
                            return True, (
                                f"Firmware '{os.path.basename(self.bin_path)}' berhasil dipasang ke {port_name}!\n"
                                f"Controller sedang restart ke firmware terbaru (pengaturan WiFi/SSID tetap aman)."
                            )
                        except Exception as exc:
                            last_err = f"[{cm}@{b_rate}] {exc}"
                        finally:
                            if esp is not None and getattr(esp, "_port", None) is not None:
                                try:
                                    esp._port.close()
                                except Exception:
                                    pass
                                time.sleep(0.12)
        finally:
            EspLog.instance = prev_esp_log
            EsptoolLogger.instance = prev_tool_log

        if is_native:
            return False, (
                f"Gagal masuk Recovery Mode lewat port USB ({port_name}): {last_err}\n\n"
                f"Tips: Colok kabel ke port COM (auto-reset), ATAU di port USB tahan tombol BOOT → tekan RST → lepas BOOT lalu klik Update lagi."
            )
        return False, (
            f"Gagal flash via Recovery Mode di {port_name}: {last_err}\n"
            f"Pastikan kabel USB data terpasang di port COM dan saklar/daya controller cukup."
        )

    def run(self):
        if not SERIAL_AVAILABLE:
            self.upgrade_finished.emit(False, "Modul serial tidak tersedia.")
            return
        if not self.bin_path or not os.path.exists(self.bin_path):
            self.upgrade_finished.emit(False, "File firmware (.mtfw) tidak ditemukan.")
            return

        try:
            with open(self.bin_path, "rb") as f:
                fw_data = f.read()
        except Exception as e:
            self.upgrade_finished.emit(False, f"Gagal membaca file firmware: {e}")
            return

        fw_size = len(fw_data)
        if fw_size < 16384 or fw_size > 8388608:
            self.upgrade_finished.emit(False, f"Ukuran file firmware tidak valid ({fw_size} bytes). Pastikan memilih file MixTrix Firmware (.mtfw) yang benar.")
            return
        is_mtfw = fw_data[:8] == _MTFW_MAGIC
        is_trzk = fw_data[:8] == _TRZK_MAGIC
        is_raw_bin = (fw_data[0] == 0xE9)
        if not (is_mtfw or is_trzk or is_raw_bin):
            self.upgrade_finished.emit(
                False,
                "Header file firmware tidak valid (bukan paket .mtfw terenkripsi resmi MixTrix).\n"
                "Pastikan menggunakan file MixTrix Firmware (.mtfw) resmi agar controller aman."
            )
            return

        SerialDeviceScanner.mark_port_uploading(self.port_name, True)
        ControllerLiveSync.instance().set_enabled(False)
        ControllerLiveSync.instance().release_port(self.port_name)
        port_lock = SerialDeviceScanner.get_port_lock(self.port_name)
        port_lock.acquire()

        ser = None
        try:
            if self.force_bootloader:
                ok_bt, msg_bt = self._flash_via_esptool_bootloader(fw_data, self.port_name)
                self.upgrade_finished.emit(ok_bt, msg_bt)
                return

            self.progress.emit(2, f"Menghubungkan ke {self.port_name} ({self.baudrate} baud)...")
            ready = False
            try:
                ser = open_serial_port(self.port_name, baud_rate=self.baudrate, timeout=0.8, write_timeout=1.5)
                time.sleep(0.12)
                ser.reset_input_buffer()
                ser.write(b"\n")
                ser.flush()
                time.sleep(0.05)
                ser.reset_input_buffer()

                self.progress.emit(5, f"Memulai mode upgrade firmware ({fw_size / 1024:.1f} KB)...")
                ser.write(f"TRZK_FW_UP:{fw_size}\n".encode("utf-8"))
                ser.flush()

                # Wait up to 2.2s for READY_FW; if unresponsive/timeout, auto-switch to Bootloader!
                t_end = time.time() + 2.2
                buf = bytearray()
                while time.time() < t_end:
                    n = ser.in_waiting
                    if n > 0:
                        buf.extend(ser.read(n))
                        txt = buf.decode("utf-8", errors="ignore")
                        for line in txt.splitlines():
                            s = line.strip()
                            if s == "READY_FW":
                                ready = True
                                break
                            if s.startswith("TRZK_FW_ERR:"):
                                self.upgrade_finished.emit(False, s.split(":", 1)[1].strip())
                                return
                        if ready:
                            break
                    time.sleep(0.02)
            except (serial.SerialTimeoutException, serial.SerialException, OSError):
                ready = False

            if not ready:
                if ser is not None:
                    try:
                        ser.close()
                    except Exception:
                        pass
                    ser = None
                time.sleep(0.15)
                ok_bt, msg_bt = self._flash_via_esptool_bootloader(fw_data, self.port_name)
                self.upgrade_finished.emit(ok_bt, msg_bt)
                return

            try:
                ser.write_timeout = 8.0
            except Exception:
                pass

            # Stream firmware in 4096-byte blocks, waiting for ACK every 32KB
            chunk_size = 4096
            sent = 0
            since_ack = 0
            fw_ok = False
            while sent < fw_size:
                block = fw_data[sent:sent + chunk_size]
                ser.write(block)
                sent += len(block)
                since_ack += len(block)

                if since_ack >= 32768 or sent >= fw_size:
                    ser.flush()
                    since_ack = 0
                    # Wait for ACK
                    ack_end = time.time() + 8.0
                    ack_ok = False
                    abuf = bytearray()
                    while time.time() < ack_end:
                        try:
                            n = ser.in_waiting
                        except (serial.SerialException, OSError):
                            if sent >= fw_size:
                                ack_ok = True
                                fw_ok = True
                                break
                            raise
                        if n > 0:
                            abuf.extend(ser.read(n))
                            atxt = abuf.decode("utf-8", errors="ignore")
                            for line in atxt.splitlines():
                                s = line.strip()
                                if s == "TRZK_FW_OK":
                                    ack_ok = True
                                    fw_ok = True
                                    break
                                if s == "ACK":
                                    ack_ok = True
                                    break
                                if s.startswith("TRZK_FW_ERR:"):
                                    self.upgrade_finished.emit(False, s.split(":", 1)[1].strip())
                                    return
                            if ack_ok:
                                break
                        time.sleep(0.005)
                    if not ack_ok:
                        self.upgrade_finished.emit(False, "Timeout menunggu ACK dari controller saat menulis firmware.")
                        return

                pct = 5 + int((sent / float(fw_size)) * 90)
                self.progress.emit(pct, f"Mengunggah Firmware... {sent / 1024:.0f} / {fw_size / 1024:.0f} KB ({pct}%)")

            self.progress.emit(97, "Memverifikasi & menerapkan firmware di MixTrix Controller...")
            # Wait for TRZK_FW_OK unless already received during final ACK
            if not fw_ok:
                ok_end = time.time() + 6.0
                fbuf = bytearray()
                while time.time() < ok_end:
                    try:
                        n = ser.in_waiting
                    except (serial.SerialException, OSError):
                        # Native USB CDC disconnects immediately on reboot right after TRZK_FW_OK
                        fw_ok = True
                        break
                    if n > 0:
                        fbuf.extend(ser.read(n))
                        ftxt = fbuf.decode("utf-8", errors="ignore")
                        for line in ftxt.splitlines():
                            s = line.strip()
                            if s == "TRZK_FW_OK":
                                fw_ok = True
                                break
                            if s.startswith("TRZK_FW_ERR:"):
                                self.upgrade_finished.emit(False, s.split(":", 1)[1].strip())
                                return
                        if fw_ok:
                            break
                    time.sleep(0.02)

            if fw_ok:
                self.progress.emit(100, "Upgrade Firmware Berhasil! Controller sedang restart...")
                self.upgrade_finished.emit(True, f"Firmware '{os.path.basename(self.bin_path)}' berhasil di-upgrade ke {self.port_name}! Controller sedang restart.")
            else:
                self.progress.emit(100, "Transfer firmware selesai! Controller sedang restart...")
                self.upgrade_finished.emit(True, f"Transfer firmware selesai ({fw_size / 1024:.1f} KB). Controller sedang menerapkan update & restart.")
        except Exception as e:
            self.upgrade_finished.emit(False, f"Error saat upgrade firmware: {e}")
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
            port_lock.release()
            SerialDeviceScanner.mark_port_uploading(self.port_name, False)


class LiveMirrorStreamer:
    """
    Zero-lag multi-port background USB Serial streamer for real-time WYSIWYG Live Control.
    Uses per-port latest-frame slots (drop-old-frames policy) so the Qt UI thread
    NEVER blocks or lags, capped at ~25 FPS to keep USB CDC smooth across multiple controllers.
    """
    def __init__(self, min_interval_sec: float = 0.04):
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._enabled = False
        self._port_name: Optional[str] = None
        self._ports: List[str] = []
        self._latest_by_port: Dict[str, bytes] = {}
        self._sers: Dict[str, Any] = {}
        self._min_interval = min_interval_sec
        self._last_sent = 0.0
        self._ser = None
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="MixTrixLiveMirror", daemon=True)
        self._thread.start()

    def set_enabled(self, enabled: bool, port_name: Optional[str] = None, ports: Optional[List[str]] = None):
        with self._lock:
            norm_ports: List[str] = []
            for p in (ports or ([port_name] if port_name else [])):
                ps = str(p or "").strip()
                if ps and ps != "SIMULATION" and ps not in norm_ports:
                    norm_ports.append(ps)
            self._enabled = bool(enabled and norm_ports and SERIAL_AVAILABLE)
            if not self._enabled:
                self._close_locked()
                self._ports = []
                self._port_name = None
                self._latest_by_port.clear()
            else:
                for dead_p in list(self._sers.keys()):
                    if dead_p not in norm_ports:
                        self._close_port_locked(dead_p)
                self._ports = norm_ports
                self._port_name = norm_ports[0]
                for dead_p in list(self._latest_by_port.keys()):
                    if dead_p not in norm_ports:
                        self._latest_by_port.pop(dead_p, None)
        self._event.set()

    def set_targets(self, ports: List[str]):
        """Updates active Live Control port list without resetting active ports that remain connected."""
        with self._lock:
            if not self._enabled or not SERIAL_AVAILABLE:
                return
            norm_ports: List[str] = []
            for p in (ports or []):
                ps = str(p or "").strip()
                if ps and ps != "SIMULATION" and ps not in norm_ports:
                    norm_ports.append(ps)
            for dead_p in list(self._sers.keys()):
                if dead_p not in norm_ports:
                    self._close_port_locked(dead_p)
            self._ports = norm_ports
            self._port_name = norm_ports[0] if norm_ports else None
            for dead_p in list(self._latest_by_port.keys()):
                if dead_p not in norm_ports:
                    self._latest_by_port.pop(dead_p, None)
        self._event.set()

    def is_enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def has_open_port(self, port_name: str) -> bool:
        with self._lock:
            return bool(self._enabled and port_name in self._ports)

    def push_frame(self, raw_rgb_bytes: bytes):
        """Non-blocking O(1) push to default port from UI thread; drops stale un-sent frames immediately."""
        if not raw_rgb_bytes:
            return
        with self._lock:
            if not self._enabled or SerialDeviceScanner.is_uploading or not self._port_name:
                return
            self._latest_by_port[self._port_name] = raw_rgb_bytes
        self._event.set()

    def push_frame_for_port(self, port_name: str, raw_rgb_bytes: bytes):
        """Non-blocking O(1) per-device push for multi-unit Live Control routing."""
        if not raw_rgb_bytes or not port_name:
            return
        with self._lock:
            if not self._enabled or SerialDeviceScanner.is_uploading:
                return
            if port_name not in self._ports:
                return
            self._latest_by_port[port_name] = raw_rgb_bytes
        self._event.set()

    def shutdown(self):
        with self._lock:
            self._stop = True
            self._enabled = False
            self._close_locked()
        self._event.set()

    def _close_port_locked(self, port_name: str):
        ser = self._sers.pop(port_name, None)
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass
        if self._ser is ser:
            self._ser = None

    def _close_locked(self):
        for p in list(self._sers.keys()):
            self._close_port_locked(p)
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def _run(self):
        while True:
            self._event.wait(timeout=0.5)
            self._event.clear()
            with self._lock:
                if self._stop:
                    self._close_locked()
                    return
                if not self._enabled or not self._ports or SerialDeviceScanner.is_uploading:
                    self._close_locked()
                    continue
                pending = dict(self._latest_by_port)
                self._latest_by_port.clear()

            if not pending:
                continue

            now = time.perf_counter()
            wait_s = self._min_interval - (now - self._last_sent)
            if wait_s > 0.001:
                time.sleep(wait_s)

            for port_name, payload in pending.items():
                if not payload:
                    continue
                try:
                    with self._lock:
                        if not self._enabled or SerialDeviceScanner.is_uploading or port_name not in self._ports:
                            continue
                        ser = self._sers.get(port_name)
                        if ser is None or not ser.is_open:
                            ser = serial.Serial()
                            ser.port = port_name
                            ser.baudrate = 2000000
                            ser.timeout = 0.05
                            ser.write_timeout = 0.20
                            configure_serial_dtr_rts(ser, port_name)
                            ser.open()
                            time.sleep(0.04)
                            try:
                                ser.reset_input_buffer()
                                ser.write(b"\n")
                                ser.flush()
                            except Exception:
                                pass
                            self._sers[port_name] = ser
                            if port_name == self._port_name:
                                self._ser = ser
                    header = f"TRZK_LIVE:{len(payload)}\n".encode("ascii")
                    ser.write(header + payload)
                    ser.flush()
                    if ser.in_waiting > 512:
                        ser.reset_input_buffer()
                except Exception:
                    with self._lock:
                        self._close_port_locked(port_name)
                    time.sleep(0.05)
            self._last_sent = time.perf_counter()
