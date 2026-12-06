# Trisuka Composer

Aplikasi Desktop Full Native Python GUI (PySide6) bertema Dark Mode profesional untuk sekuensial dan kontrol visual **LED Payung** (1.395 LEDs) dan **Leviwand** (58 LEDs POV Wand).

![App Icon](assets/icons/app_icon.png)

## Fitur Utama & Arsitektur

### 1. Top Menu Bar & Sistem File Project (.tcp)
- **Menu Bar**: File, Media, Edit, Track, Tools, Help.
- **File Menu**:
  - `New (Ctrl+N)`: Membuat project kosong baru.
  - `Open... (Ctrl+O)`: Membuka file project `.tcp` (Trisuka Composer Project).
  - `Open Recent >`: Daftar project yang baru saja dibuka.
  - `Open Autosave >`: Pemulihan otomatis snapshot project.
  - `Import... (Ctrl+I)`: Import file `.tcp` atau aset eksternal.
  - `Save (Ctrl+S)` & `Save As... (Ctrl+Shift+S)`: Simpan project aktif.
  - `Export >`: Export project bundle `.tcp` beserta seluruh aset gambar & audio di dalamnya agar portabel antar PC.
  - *Tanpa tombol "Download .bin"*: Seluruh pengiriman data ke hardware dilakukan langsung secara in-memory (RAM) via USB CDC Serial ke Bank Controller.
- **Tombol Kanan**: "Devices" dan "Upload" (Magenta `#ff007f`).

### 2. Panel Kiri Atas - Asset & Media Library (Tab "Images" | "Colors")
- **Tab "Colors"**: Grid preset animasi prosedural (Solid, Gradient, Rainbow, Flash, Dots, Pulse) serta efek transisi Fade (Fade In, Fade Out, Crossfade) yang dapat di-drag & drop langsung ke track timeline.
- **Tab "Images"**: Search bar ("Default Library"), aset kompatibel untuk LED Payung maupun Leviwand, serta mendukung penambahan file gambar/video melalui tombol `+` maupun Drag-and-Drop langsung dari Windows Explorer.

### 3. Panel Kiri Bawah - Inspector / Pengaturan Animasi
- Status default saat belum ada elemen dipilih: *"Select element or track."*
- Properti lengkap elemen terpilih:
  - Header: Nama materi & resolusi / status default.
  - Accordion **Sizing**: Repeats (dengan lock aspect ratio 🔒), Scale slider (indikator lines/s), Spacing slider, Repeat V, Hoop Repeat V, Cyr Wheel Repeat V, Aerial Hoop Repeat V.
  - Accordion **Transformations**: Rotation (0, 90, 180, 270), Flip Horizontal, Flip Vertical.
  - Accordion **Adjustments**: Brightness slider (0-100%), Gamma Correction slider (0.5-3.0, default 2.2). Perubahan langsung memperbarui kontras dan tampilan titik LED secara real-time.
  - Accordion **Stabilize & Warp**: POV Stretch, Perspective.
  - Accordion **FPS Settings**: Default 25 FPS.

### 4. Panel Kanan Atas - LED Dot Simulator Preview
- Kanvas hitam berbasis `QPainter` dengan efek glowing/bloom real-time.
- Tombol mode: **Dynamic**, **Static**, **Vertical** (aksen biru `#00a8ff`), dan checkbox **Video**.
- Tampilan titik LED otomatis menyesuaikan track aktif:
  - **LED Payung**: Simulasi matriks 33 baris center-aligned zig-zag (total 1.395 LED).
  - **Leviwand**: Barisan vertikal 58 LED (POV wand) dengan label nama track (contoh: *"58 Visual Wand 1"*).

### 5. Toolbar Timeline & Add Device Menu
- Tombol **+ New track**: Menu dropdown "Add Device" berisi pilihan:
  1. *LED Payung* (1.395 LEDs, 33 Rows Center-Aligned Zig-Zag, 25 FPS)
  2. *Leviwand* (58 LEDs Single-Line Vertical Array, 25 FPS)
- Indikator waktu digital biru (`00:00.000`), Play (▶), Pause (⏸), Stop (⏹).
- Indikator Start & End magenta (`00:00.000`), Speed/Loop, Brightness (100%), Seq. repeat, Realtime, Undo, Redo, Zoom In, Zoom Out.

### 6. Timeline, Range Slider, Drag & Drop, dan Audio Waveform
- **Ruler Waktu & Range Slider**: Ticks biru dengan dual-handle slider magenta untuk menentukan batas Start Frame & End Frame secara interaktif.
- **Area Track Device**: Klip materi dapat di-drag, digeser, dan di-trim ujungnya.
- **Track Audio Waveform**: Ikon piringan musik hijau (DJ Vinyl) di sebelah kiri, mendukung Drag-and-Drop file audio (WAV/MP3) dan visualisasi gelombang suara (peaks waveform) tersinkronisasi.
- **Status Bar**: Menampilkan status USB CDC, jumlah Track & Element, serta waktu Start & End.

### 7. Modal Dialog "Upload" (Direct USB to Bank)
- Buka via tombol **Upload** di pojok kanan atas atau shortcut keyboard **`U`**.
- **Layout 2 Area**:
  - *Area Kiri*: Kolom "Select track:" (highlight putih saat aktif) & Kolom "Select devices:" dengan checkbox "Active: [x]".
  - *Area Kanan*: Panel "Select bank:" (Bank 1 sampai 12), status koneksi real-time ("No device connected" atau "Connected (COMx)"), dan tombol "Upload to Bank".
- **Pemrosesan Frame di RAM**:
  - **Gamma Correction & Brightness Limiter**: Diterapkan via OpenCV & NumPy LUT:
    `gamma_lut = np.array([((i / 255.0) ** gamma_val) * 255 * brightness_factor for i in range(256)], dtype=np.uint8)`
    `cv2.LUT(frame_rgb, gamma_lut)`
  - **Mapping Byte LED Payung**: 1.395 LEDs x 3 byte RGB = 4.185 byte per frame (33 baris zig-zag).
  - **Mapping Byte Leviwand**: 58 LEDs x 3 byte RGB = 174 byte per frame (kolom vertikal).
  - Streaming byte binary langsung via USB CDC serial protocol `TRZK_UP:` ke slot memori Bank tanpa file .bin di harddisk. Tersedia juga opsi Test Simulation loopback.

### 8. Keyboard Shortcuts & Fitur Marking
- **`U` / `u`**: Membuka pop-up Dialog Upload.
- **`M` / `m`**: Membuat penanda (Cue Marking) pada posisi playhead aktif.
- **Klik Kanan pada Marking**: Menampilkan context menu:
  - *Hapus Marking*
  - *Hapus Semua Marking*
- **Spacebar**: Toggle Play / Pause.

---

## Menjalankan Aplikasi
Cukup klik ganda file `run.bat` atau jalankan:
```bash
python main.py
```

## Membangun Standalone .exe (PyInstaller)
Klik ganda file `build.bat` atau jalankan:
```bash
python build_exe.py
```
Hasil executable `.exe` mandiri siap digunakan akan tersimpan di dalam folder `dist/Trisuka Composer/Trisuka Composer.exe`.
