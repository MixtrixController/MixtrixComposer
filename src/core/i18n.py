"""
MixTrix Composer Multi-Language (ID / EN) Engine.
Persists language selection in QSettings and applies live, natural Studio Pro
translations across EVERY menu, toolbar, panel, tab, inspector, 3D stage HUD,
status bar, and popup dialog without restarting (100% offline, 0 external deps).
"""

from PySide6.QtCore import QSettings, QObject, QEvent
from PySide6.QtWidgets import (
    QApplication, QDialog, QLabel, QPushButton, QCheckBox, QRadioButton,
    QGroupBox, QLineEdit, QTextEdit, QTabWidget, QTableWidget, QComboBox, QMenu, QWidget
)
from PySide6.QtGui import QAction

_CURRENT_LANG = None
_EVENT_FILTER_REF = None


def get_language() -> str:
    global _CURRENT_LANG
    if _CURRENT_LANG is None:
        try:
            val = str(QSettings("Mixtrix", "Composer").value("ui/language", "en") or "en").lower()
            _CURRENT_LANG = "id" if val == "id" else "en"
        except Exception:
            _CURRENT_LANG = "en"
    return _CURRENT_LANG


def set_language(lang: str) -> str:
    global _CURRENT_LANG
    _CURRENT_LANG = "id" if str(lang).lower() == "id" else "en"
    try:
        qs = QSettings("Mixtrix", "Composer")
        qs.setValue("ui/language", _CURRENT_LANG)
        qs.sync()
    except Exception:
        pass
    return _CURRENT_LANG


def tr(id_text: str, en_text: str) -> str:
    return en_text if get_language() == "en" else id_text


# Natural Studio Pro bidirectional translation pairs (ID <-> EN)
_TEXT_PAIRS = [
    # Menus & File / Media / Edit / Device / Tools / Help
    ("Berkas", "File"),
    ("Project Baru", "New Project"),
    ("Buka Project...", "Open Project..."),
    ("Project Terakhir", "Open Recent"),
    ("Buka Autosave", "Open Autosave"),
    ("Import Project...", "Import Project..."),
    ("Simpan", "Save"),
    ("Simpan Sebagai...", "Save As..."),
    ("Ekspor", "Export Menu"),
    ("Pack Project Portabel (.mtcp)...", "Pack Portable Project (.mtcp)..."),
    ("Template Project", "Project Templates"),
    ("Simpan Setup sebagai Template...", "Save Setup as Template..."),
    ("Buka dari Template...", "Open from Template..."),
    ("Export Simulasi 2D (.mp4 + Audio)...", "Export 2D Simulation (.mp4 + Audio)..."),
    ("Export Simulasi 3D (.mp4 + Audio)...", "Export 3D Simulation (.mp4 + Audio)..."),
    ("Tambah Gambar...", "Add Image..."),
    ("Tambah Video...", "Add Video..."),
    ("Import ke Media Library...", "Import to Media Library..."),
    ("Import Audio (WAV/MP3/M4A)...", "Import Audio (WAV/MP3/M4A)..."),
    ("Sunting", "Edit"),
    ("Urungkan (Undo)", "Undo"),
    ("Ulangi (Redo)", "Redo"),
    ("Salin (Copy)", "Copy"),
    ("Tempel (Paste)", "Paste"),
    ("Pilih Semua", "Select All"),
    ("Potong Klip (S)", "Slice / Split Clip (S)"),
    ("Pangkas Kanan (W)", "Trim Right (W)"),
    ("Pangkas Kiri (Q)", "Trim Left (Q)"),
    ("Perangkat", "Device"),
    ("Tambah Payung LED", "Add LED Umbrella"),
    ("Add Payung V1 Device", "Add LED Umbrella V1"),
    ("Payung V1", "Umbrella V1"),
    ("Tambah Kostum LED", "Add LED Costume"),
    ("Tambah Leviwand LED", "Add LED Leviwand"),
    ("Duplikat Device Aktif", "Duplicate Active Device"),
    ("Duplikat Device (Ctrl+D)", "Duplicate Device (Ctrl+D)"),
    ("Alat Studio", "Tools"),
    ("Studio Teks / Countdown / Logo...", "Text / Countdown / Logo Studio..."),
    ("Preset Combo Saya...", "My Preset Combos..."),
    ("Show Mode — Layar Penuh 3D (F11)", "Show Mode — Fullscreen 3D (F11)"),
    ("Canvas Studio Multi-Device [Owner Pro]...", "Multi-Device Canvas Studio [Owner Pro]..."),
    ("Group Chaser / Efek Gelombang...", "Group Chaser / Wave FX..."),
    ("Render ke Bank Controller (U)...", "Render to Controller Bank (U)..."),
    ("Asosiasikan File .mtcp ke Windows", "Associate .mtcp Files in Windows"),
    ("Bantuan", "Help"),
    ("Tutorial & Panduan Cepat...", "Quick Start & Tutorials..."),
    ("Fitur MixTrix Composer", "MixTrix Composer Features"),
    ("Fitur-Fitur MixTrix Composer", "MixTrix Composer Highlights"),
    ("Pintasan Keyboard (F1)", "Keyboard Shortcuts (F1)"),
    ("Riwayat Versi & Changelog", "Changelog & Releases"),
    ("Cek Update Otomatis...", "Check for Updates..."),
    ("Bahasa / Language", "Language / Bahasa"),
    ("Tentang MixTrix Composer", "About MixTrix Composer"),
    ("Cek Update", "Check Updates"),
    ("Salin Info", "Copy Info"),
    ("✓ Disalin", "✓ Copied"),

    # Top bar / Toolbar / Status bar
    ("+ Device Baru", "+ New Device"),
    ("Payung", "Umbrella"),
    ("Kostum LED", "LED Costume"),
    ("All", "All"),
    ("▶ Play Bank", "▶ Play Bank"),
    ("Sync Marking", "Beat Sync"),
    ("Otomasi susun materi mengikuti titik marking beat", "Auto-arrange clips along beat markers"),
    ("Sync Marking Studio: Otomasi Susun, Potong & Random Animasi Mengikuti Marking", "Sync Marking Studio: Auto-arrange, slice & smart randomize to beats"),
    ("Garis Bantu", "Guide"),
    ("Ikuti Pink", "Follow Pink"),
    ("Aktifkan / Nonaktifkan Garis Bantu Kursor (Guide Line) — tekan M untuk buat Marking di posisi Guide", "Toggle cursor guide line — press M to drop a marker at guide position"),
    ("Otomatis ikuti batas akhir Marking Pink ke materi terakhir di Timeline", "Auto-extend pink end range to match last timeline clip"),
    ("Magnet: Aktifkan / Nonaktifkan Magnetic Snapping (Klip, Marking & Guide)", "Toggle magnetic snapping for clips, markers & guide"),
    ("Zoom Fit Semua Materi & Lagu dalam 1 Layar (Shift+Z)", "Fit entire timeline in view (Shift+Z)"),
    ("Tampilkan / Sembunyikan Panel Video Preview (MP4)", "Show / hide Reference Video Preview (MP4)"),
    ("Stream tampilan simulator langsung ke Payung/Leviwand via USB tanpa perlu render", "Stream simulator live to controllers over USB without rendering"),
    ("Perangkat MixTrix Controller tidak terhubung.", "No MixTrix Controller connected."),
    ("Belum ada device terhubung", "No controller connected"),
    ("Pilih Bank untuk diputar & disinkronkan di controller", "Select Bank slot to play & sync across controllers"),
    ("Global Brightness (Kecerahan LED)", "Global Brightness (LED Output)"),
    ("Status Hardware MixTrix Controller — Klik untuk buka Devices", "Hardware status — Click to open Devices Manager"),
    ("Lihat unit controller sebelumnya", "Previous connected controller"),
    ("Lihat unit controller berikutnya", "Next connected controller"),
    ("✦ Video Preview (MP4)", "✦ Video Preview (MP4)"),
    ("Pilih Video", "Load Video"),
    ("Tutup", "Close"),
    ("Batal", "Cancel"),
    ("Selesai", "Done"),
    ("Lanjut Simpan...", "Continue & Save..."),

    # Panels & Inspector & Asset Library
    ("Pustaka Materi", "Asset Library"),
    ("Inspektor", "Inspector"),
    ("Pengaturan Device", "Device Settings"),
    ("Pengaturan Klip", "Clip Settings"),
    ("Nama Device:", "Device Name:"),
    ("Pilih Device di panggung", "Select a device on stage"),
    ("Tidak ada device dipilih", "No device selected"),
    ("Pilih klip di Timeline lalu klik 'Simpan ke Preset Favorit' di Inspector.", "Select a clip on Timeline then click 'Save to Favorites' in Inspector."),
    ("Pilih klip di Timeline lalu klik '★ Simpan ke Preset Favorit' di Inspector.", "Select a clip on Timeline then click '★ Save to Favorite Presets' in Inspector."),
    ("Klik kanan klip di Timeline → '★ Simpan ke Preset Saya'. Drag/Double-Click untuk masukkan, atau Klik Kanan kartu untuk tempel efek.", "Right-click a clip on Timeline → 'Save to My Presets'. Drag/Double-Click to insert, or Right-Click card to apply FX."),
    ("Lipat / Buka Panel Library", "Collapse / Expand Asset Library"),
    ("Lipat Asset Library agar Stage & Canvas lebih lega", "Collapse Asset Library for wider Stage & Canvas workspace"),
    ("Hapus file dari My Media", "Remove file from My Media"),
    ("✦ Terapkan Efek ke Klip Terpilih", "✦ Apply FX to Selected Clips"),
    ("Cari Media Saya...", "Search My Media..."),
    ("Cari Animasi (.gif, .bin)...", "Search Animations..."),
    ("Preset Bawaan (Gambar)", "Default Presets (Images)"),
    ("★ Simpan ke Preset Favorit", "★ Save to Favorite Presets"),
    ("Simpan ke Preset Favorit", "Save to Favorite Presets"),
    ("+ Simpan Palet", "+ Save Palette"),
    ("Efek Strobe / Kedip", "Strobe / Flash FX"),
    ("Kecepatan Strobe:", "Strobe Speed:"),
    ("Intensitas:", "Intensity:"),
    ("Saturasi:", "Saturation:"),
    ("Kecerahan:", "Brightness:"),
    ("Putar Mundur (Reverse)", "Reverse Playback"),
    ("Musik pengiring & video referensi pertunjukan", "Backing track & stage reference video"),
    ("File: Belum ada file audio", "File: No audio loaded"),
    ("File: Belum ada file video", "File: No video loaded"),
    ("Pilih Audio", "Load Audio"),
    ("Hapus Audio", "Remove Audio"),
    ("Mute Audio Musik", "Mute Music Audio"),
    ("Pilih Video (MP4)", "Load Video (MP4)"),
    ("Hapus Video", "Remove Video"),
    ("Mute Audio Video", "Mute Video Audio"),
    ("Tampilkan Panel Video Preview", "Show Video Preview Panel"),
    ("Teks:", "Text:"),
    ("Gaya Font:", "Font Style:"),
    ("Ukuran:", "Size:"),
    ("Warna:", "Color:"),
    ("Animasi Gerak:", "Motion Mode:"),
    ("Posisi Payung:", "Umbrella Ring:"),
    ("Mode Background:", "Background Mode:"),
    ("Efek Gerak Gambar / Logo:", "Image / Logo Motion FX:"),
    ("Tip: Atur kecepatan animasi di slider Speed / Freq pada bagian Colors & Speed.", "Tip: Adjust animation speed using Speed / Freq under Colors & Speed."),
    ("Warna 1 (Utama):", "Color 1 (Main):"),
    ("Warna 2 (Kedua):", "Color 2 (Secondary):"),
    ("Palet Cepat:", "Quick Palette:"),
    ("Kecepatan:", "Speed / Freq:"),
    ("Rotasi:", "Rotation:"),
    ("Geser X:", "Shift X:"),
    ("Geser Y:", "Shift Y:"),
    ("Balik Horizontal", "Flip Horizontal"),
    ("Balik Vertikal", "Flip Vertical"),
    ("Resolusi:", "Resolution:"),
    ("Tampilkan Nama Payung (Label)", "Show Device Labels"),
    ("Tampilkan Watermark Judul Show & Timecode", "Show Title & Timecode Watermark"),
    ("Pengaturan Export Video Simulasi 3D", "3D Stage Video Export Settings"),
    ("Export Video Simulasi Sukses", "Simulation Video Exported"),

    # Timeline & Blocking Context Menus
    ("Reset Marking Pink (00:00 → Akhir Materi)", "Reset Pink Range (00:00 → End of Show)"),
    ("Hapus Semua Marking", "Clear All Markers"),
    ("★ Simpan ke Preset Saya (Combo)...", "★ Save to My Preset Combos..."),
    ("Auto Beat Marking...", "Auto Beat Marking..."),
    ("⚡ Otomasi Materi ke Marking...", "⚡ Sync Clips to Beat Markers..."),
    ("Hapus Audio Track (Del)", "Delete Audio Track (Del)"),
    ("Reset Posisi ke 00:00", "Reset Start to 00:00"),
    ("✂ Split Layer (S)", "✂ Split Layer (S)"),
    ("⇤ Trim Start (Q)", "⇤ Trim Start (Q)"),
    ("⇥ Trim End (W)", "⇥ Trim End (W)"),
    ("⧉ Clone Layer (Ctrl+D)", "⧉ Clone Layer (Ctrl+D)"),
    ("🔄 Swap Visual...", "🔄 Swap Visual..."),
    ("🔄 Scan Ulang USB Device", "🔄 Rescan USB Controllers"),
    ("✖ Tidak Terhubung / Matikan Live Control", "✖ Disconnect / Stop Live Control"),
    ("Tidak ada device MixTrix terhubung USB", "No MixTrix controller connected via USB"),
    ("Ubah Nama Formasi...", "Rename Formation..."),
    ("Potong / Split di Playhead (S)", "Split Blocking at Playhead (S)"),
    ("Potong Bagian Kiri ke Playhead (Q)", "Trim Start to Playhead (Q)"),
    ("Potong Bagian Kanan ke Playhead (W)", "Trim End to Playhead (W)"),
    ("Duplikat Blocking Ini (Ctrl+D)", "Duplicate Blocking (Ctrl+D)"),
    ("Hapus Blocking Ini (Del)", "Delete Blocking (Del)"),

    # 3D Stage & Master Canvas Controls
    ("Label", "Labels"),
    ("Cermin", "Mirror"),
    ("Kunci", "Lock"),
    ("Kedalaman", "Depth"),
    ("Atas", "Up"),
    ("Depan", "Front"),
    ("Lepas Link", "Unlink"),
    ("Grup", "Group"),
    ("⌖ Kamera", "⌖ Camera"),
    ("⚙ Opsi", "⚙ Options"),
    ("Tengahkan Panggung", "Center Stage"),
    ("Tampilkan / sembunyikan nama unit di preview 3D", "Show / hide unit names in 3D Stage"),
    ("Edit & tampilkan semua device di panggung", "Show & edit all devices on stage"),
    ("Pilih fokus grup spesifik (Payung / Kostum) pada Live 3D", "Focus specific device group (Umbrella / Costume) in Live 3D"),
    ("Pilih fokus grup spesifik (Payung / Kostum) — device lain jadi bayangan", "Focus specific device group — ghost other devices"),
    ("Pilih grup Canvas Mapper (Payung / Kostum LED)", "Select Canvas Mapper target group"),
    ("Canvas Semua Device sekaligus (Payung + Kostum LED)", "Unified Canvas across all devices"),
    ("Stage Fit — Paskan skala media ke seluruh unit", "Stage Fit — Fit visual scale across all units"),
    ("Center — Tengahkan Visual Media atau Formasi Stage Rig secara otomatis", "Center — Center canvas visual or stage formation"),
    ("Snap — Magnetic Stage Alignment", "Snap — Magnetic Stage Alignment"),
    ("Grid — Tampilkan Grid Panggung (Center + Kiri/Kanan/Atas/Bawah)", "Grid — Show Stage Alignment Grid"),
    ("Mirror — Balik Horizontal Visual Canvas", "Mirror — Flip Canvas Horizontally"),
    ("Lompat ke Keyframe sebelumnya", "Jump to previous keyframe"),
    ("Lompat ke Keyframe berikutnya", "Jump to next keyframe"),
    ("Hapus Keyframe Canvas yang dipilih atau pada Playhead (Del)", "Delete selected / playhead canvas keyframe (Del)"),
    ("Backdrop Dimmer — Terang/Redupkan latar video/gambar di preview Canvas", "Backdrop Dimmer — Adjust backdrop brightness"),
    ("Tambah atau ganti formasi Stage Blocking dari Preset Bawaan maupun Custom Preset", "Add or switch Stage Blocking formation"),
    ("Simpan formasi Blocking 3D saat ini ke daftar Preset", "Save current 3D blocking to Presets"),
    ("Fokus kamera 3D ke formasi aktif atau tengahkan Stage Rig (X=0, Y=0)", "Focus 3D camera or center stage rig"),
    ("Durasi transisi diatur dari jarak garis kuning putus-putus antar box blocking", "Transition duration follows dashed yellow gap between blocks"),
    ("Hubungkan device lain ke Parent pada blocking ini (bisa banyak grup link terpisah!)", "Link device to Parent for this blocking"),
    ("Lepas link untuk device yang dipilih pada blocking ini saja (misal saat payung diletakkan di lantai)", "Unlink selected device for this blocking only"),
    ("Export 1080p Full HD 3D Stage Simulation Video (.mp4 + Audio)", "Export 1080p Full HD 3D Stage Video (.mp4 + Audio)"),
    ("Centang bebas unit mana saja (minimal 1 unit)", "Select any units freely (min. 1 unit)"),

    # Render / Upload Dialog
    ("Render ke Controller Bank", "Render to Controller Bank"),
    ("— Direct USB High-Speed Transfer", "— Direct USB High-Speed Transfer"),
    ("Batch USB Routing", "Batch USB Routing"),
    ("Single Controller", "Single Controller"),
    ("Track Timeline:", "Timeline Track:"),
    ("Controller Terhubung:", "Connected Controllers:"),
    ("Slot Bank:", "Bank Slot:"),
    ("Aktif", "Active"),
    ("Scan Hardware", "Scan Hardware"),
    ("Hide LED Selection Bank", "Hide LED Selection Bank"),
    ("Hubungkan device untuk mengatur indikator P1 (Display tetap aktif)", "Connect a controller to toggle P1 LED indicator (Display stays active)"),
    ("Sembunyikan indikator LED Pilih/Lock Bank pada payung (jalur P1), Display tetap tampil", "Hide P1 Bank selection/lock indicator LED on umbrella (Display stays visible)"),
    ("● Belum ada controller terhubung", "● No controller connected"),
    ("Power Saver (Max Brightness):", "Power Saver (Max Brightness):"),
    ("Memeriksa media & estimasi baterai...", "Checking media & battery estimate..."),
    ("Hapus Bank", "Clear Bank"),
    ("Kosongkan file pada bank terpilih di controller", "Erase files on the selected bank slot"),
    ("Batal Render", "Cancel Render"),
    ("Hentikan proses render dan pengiriman data ke controller", "Stop rendering and USB transfer"),
    ("Batch Export Materi", "Batch Export"),
    ("Render ke Bank", "Render to Bank"),
    ("Mapping Materi Track ➔ Target MixTrix Controller (Auto-Optimal Streaming)", "Track-to-Controller Routing (Auto-Optimal USB Streaming)"),
    ("Target Bank:", "Target Bank:"),
    ("Auto-Match", "Auto-Match"),
    ("Materi Track", "Timeline Track"),
    ("Target Controller", "Target Controller"),
    ("Aksi Unit", "Unit Actions"),
    ("Progress & Status", "Progress & Status"),
    ("Menyiapkan daftar routing controller...", "Preparing controller routing table..."),
    ("Test Sync All", "Test Sync All"),
    ("Putar & sinkronkan seluruh controller USB yang ter-mapping secara bersamaan", "Play & sync all mapped USB controllers simultaneously"),
    ("Clear Bank All", "Clear Bank All"),
    ("Hapus isi Target Bank di seluruh controller yang terpilih sekaligus", "Clear selected bank slot across all mapped controllers"),
    ("Retry Failed", "Retry Failed"),
    ("Batal Batch", "Cancel Batch"),
    ("Batch Render USB", "Batch Render USB"),
    ("Export Materi", "Export"),

    # Devices Dialog
    ("— Hardware Devices (MixTrix Controller Ports)", "— Hardware Devices (MixTrix Controller Ports)"),
    ("Channel Sync Wireless (CH 1–16) agar beberapa stage di 1 venue tidak bentrok", "Wireless Sync Channel (CH 1–16) to isolate multiple stages"),
    ("Terapkan Channel Sync ini ke semua controller yang terhubung", "Apply Sync Channel to all connected controllers"),
    ("Memindai perangkat MixTrix Controller via USB...", "Scanning MixTrix Controllers over USB..."),
    ("Tidak Ada Perangkat Controller Terdeteksi", "No MixTrix Controller Detected"),
    ("0 perangkat terdeteksi via USB Serial.", "0 devices detected via USB Serial."),
    ("Nama Display diambil otomatis dari materi aktif di Bank 1", "Display name automatically tracks active Bank 1 media"),
    ("Kedipkan LED unit fisik secara langsung (aman saat USB standby)", "Blink physical unit LEDs to identify port"),
    ("Ubah Nama / SSID", "Rename Unit"),
    ("Password WiFi", "Wi-Fi Password"),
    ("Ubah password hotspot WiFi controller (8–32 karakter)", "Change controller hotspot password (8–32 chars)"),
    ("Sembunyikan SSID WiFi agar tidak muncul di scan HP umum (sinkronasi nirkabel tetap berjalan normal)", "Hide Wi-Fi SSID from public scans (wireless sync unaffected)"),
    ("Sync Channel (CH 1–16): bedakan channel tiap panggung di 1 venue agar tidak saling terima sinyal", "Sync Channel (CH 1–16): separate nearby stages in the same venue"),
    ("Unduh & pasang firmware resmi MixTrix Controller secara online (wajib koneksi internet)", "Download & install official MixTrix firmware online"),
    ("Gagal mengubah nama device / SSID.", "Failed to update device name / SSID."),
    ("⚠ Offline — Koneksi internet diperlukan untuk upgrade firmware.", "⚠ Offline — Internet connection required for firmware update."),
    ("Memeriksa rilis firmware terbaru secara online...", "Checking latest official firmware release..."),
    ("Unduhan firmware gagal.", "Firmware download failed."),
    ("Upgrade firmware berhasil! Menunggu controller restart...", "Firmware updated! Waiting for controller reboot..."),
    ("Upgrade firmware gagal.", "Firmware update failed."),
    ("FW Lama", "Legacy FW"),

    # Beat Marker Dialog & Group Chaser & Update Dialog
    ("Auto Beat Marking — MixTrix Composer", "Auto Beat Marking — MixTrix Composer"),
    ("Auto Beat Marking", "Auto Beat Marking"),
    ("Pilih pola ketukan terbaik pada lagu/MP4 Anda, lalu terapkan sebagai marking ke timeline.", "Choose the best beat grid for your audio/video and apply markers to Timeline."),
    ("Sensitivitas Ketukan:", "Beat Sensitivity:"),
    ("Jarak Min Antar Marking:", "Min Marker Spacing:"),
    ("Hanya di Play Range (Pin Merah-Biru)", "Play Range Only"),
    ("🎲 Langsung isi timeline dengan Random Animasi Pintar menyesuaikan musik (Bass, Drop & BPM)", "🎲 Auto-fill timeline with music-reactive Smart Animations"),
    ("Pola Pergantian:", "Switch Pattern:"),
    ("Tema Warna:", "Color Theme:"),
    ("Target Track:", "Target Track:"),
    ("Mode Pintar (Speed & Animasi ikut Energi Lagu)", "Smart Mode (Speed & FX follow song energy)"),
    ("↻ Analisis Ulang", "↻ Re-Analyze"),
    ("➕ Tambah ke Marking", "➕ Append Markers"),
    ("✓ Terapkan Pilihan Marking", "✓ Apply Selected Markers"),
    ("✓ Terapkan Marking & Isi Random Animasi", "✓ Apply Markers & Fill Smart Animations"),
    ("Sync Marking Studio", "Sync Marking Studio"),
    ("— Sync Marking Studio", "— Sync Marking Studio"),
    ("Otomatis mendengarkan musik (BPM, Bass, Drop & bagian hening) untuk membuat titik marking paling pas", "Detects BPM, bass drops & breaks to place accurate beat markers"),
    ("Gaya Ketukan:", "Beat Style:"),
    ("⚡ Buat Auto Beat Marking", "⚡ Generate Beat Markers"),
    ("Animasi Prosedural", "Procedural FX"),
    ("AI otomatis mengatur Flash/Strobe Hz sesuai BPM, Audio Reactive saat drop, Fade Out saat musik turun", "Auto-tunes strobe speed to BPM, reactive punch on drops & smooth fade-outs"),
    ("✦ Generate Animasi Pintar", "✦ Generate Smart Animations"),
    ("1. Susun & Pas-kan Klip ke Antar-Marking (Sequential Fit)", "1. Sequential Fit Clips Between Markers"),
    ("2. Potong (Slice) Klip Panjang di Semua Titik Marking", "2. Slice Long Clips at All Beat Markers"),
    ("3. Isi Celah Marking dengan Klip Terpilih (Clone Pattern)", "3. Fill Marker Gaps with Selected Clip"),
    ("4. Snap Awal Klip ke Marking Terdekat", "4. Snap Clip Starts to Nearest Marker"),
    ("Terapkan ke Timeline", "Apply to Timeline"),
    ("Multi-Device Group Chaser / Wave Effect", "Multi-Device Group Chaser / Wave FX"),
    ("Otomatis mengatur waktu mulai klip antar device secara bertingkat untuk menciptakan efek ombak / ripple.", "Staggers clip start times across devices to create synchronized wave/ripple cues."),
    ("Pilih Device Target:", "Target Devices:"),
    ("Pola Ombak / Chaser Mode:", "Chaser Wave Pattern:"),
    ("Step Delay Antar Device (detik):", "Step Delay Between Devices (sec):"),
    ("Pertahankan posisi waktu klip saat ini (tidak tarik ke 0.0s)", "Preserve current clip start offset (do not anchor at 0.0s)"),
    ("✦ Terapkan Wave Effect", "✦ Apply Wave Effect"),
    ("Tidak ada track/device aktif di timeline.", "No active tracks on timeline."),
    ("Pembaruan MixTrix Composer", "MixTrix Composer Update"),
    ("— Pembaruan Aplikasi", "— Application Update"),
    ("Memeriksa pembaruan terbaru...", "Checking for updates..."),
    ("Catatan Pembaruan (Changelog):", "Release Notes (Changelog):"),
    ("↻ Cek Ulang", "↻ Recheck"),
    ("⬇ Download & Install Sekarang", "⬇ Download & Install Now"),
    ("Batal Unduh", "Cancel Download"),
    ("Menghubungkan ke server unduhan...", "Connecting to download server..."),
    ("✓ Unduhan selesai! Menjalankan Setup Installer...", "✓ Download complete! Launching installer..."),
    ("Pembaruan Firmware Controller", "Controller Firmware Update"),
    ("— Pembaruan Firmware Controller", "— Controller Firmware Update"),
    ("Catatan Pembaruan Firmware (Changelog):", "Firmware Release Notes (Changelog):"),
    ("Update Firmware Sekarang", "Update Firmware Now"),
    ("Nanti Saja", "Later"),
    ("Mengunduh paket firmware resmi...", "Downloading official firmware package..."),
    ("Pembaruan Firmware Selesai!", "Firmware Update Complete!"),
    ("Seluruh controller selesai di-update & sedang restart...", "All controllers updated & rebooting cleanly..."),
    ("Generator Teks / Countdown / Logo", "Text / Countdown / Logo Studio"),
    ("✦ Generator Teks, Countdown & Logo Panggung", "✦ Stage Text, Countdown & Logo Studio"),
    ("Mulai Hitung:", "Count From:"),
    ("Pilih File Logo PNG...", "Select PNG Logo..."),
    ("Warna Utama", "Primary Color"),
    ("Warna Ring", "Ring Color"),
    ("✦ Masukkan ke Timeline", "✦ Insert into Timeline"),
    ("✦ Preset Combo — Resep Efek, Warna & Animasi Favorit", "✦ Preset Combos — Favorite FX, Colors & Animations"),
    ("Hapus", "Delete"),
    ("✦ Terapkan ke Klip Terpilih", "✦ Apply to Selected Clip(s)"),
    ("+ Masukkan Klip", "+ Insert Clip"),

    # Additional Asset Library / Inspector / Simulator / Tutorial / Dialogs
    ("Cari Preset Gambar...", "Search Default Images..."),
    ("Search My Media (User Uploads)...", "Search Uploaded Media..."),
    ("Search Animations (.gif, .bin)...", "Search Animation Files..."),
    ("Buka Panel Inspector", "Expand Inspector Panel"),
    ("Lipat Inspector agar Stage & 2D Canvas Mapper lebih lega", "Collapse Inspector for wider Stage & 2D Canvas workspace"),
    ("Nama Device...", "Device Name..."),
    ("✦ Edit di Canvas Studio", "✦ Edit in Canvas Studio"),
    ("Buka klip [CANVAS] ini langsung di Canvas Studio", "Open this [CANVAS] clip directly in Canvas Studio"),
    ("↻ Reset Klip", "↻ Reset Clip"),
    ("Kembalikan ukuran, rotasi, warna & efek klip ke standar", "Restore clip scale, rotation, color & FX defaults"),
    ("✦ Audio & Video Inspector", "✦ Audio & Video Inspector"),
    ("Deteksi ketukan beat musik dari Audio/Video untuk membuat Marking otomatis", "Detect beat transients from Audio/Video to generate Markers"),
    ("Ketik teks di sini...", "Enter text here..."),
    ("Ujung (Row 0)", "Rim (Row 0)"),
    ("Recolor (Duo-Tone)", "Duo-Tone Recolor"),
    ("+ Save Preset", "+ Save Palette Preset"),
    ("Simpan kombinasi Color 1 & Color 2 saat ini menjadi preset palet pribadi", "Save current Color 1 & Color 2 palette preset"),
    ("Strobe Flash", "Strobe / Flash"),
    ("Audio Reactive", "Audio Reactive"),
    ("Kecerahan LED otomatis mengikuti dinamika bass & high notes musik (0% - 100%).", "LED brightness dynamically pulses to music bass & highs (0% - 100%)."),
    ("Atur kepekatan warna (0% Hitam-Putih, 100% Normal, 200% Sangat Pekat)", "Adjust color saturation (0% Monochrome, 100% Normal, 200% Vivid)"),
    ("Auto Fade In / Fade Out", "Auto Fade In / Fade Out"),
    ("Aktifkan transisi masuk & keluar halus otomatis pada klip ini (Default OFF)", "Enable smooth fade-in and fade-out transitions for this clip"),
    ("Memutar balik arah animasi / video MP4 / GIF (keren untuk efek build-up)", "Reverse animation / video playback direction"),
    ("✦ Master Stage Dimmer", "✦ Master Stage Dimmer"),
    ("Atur kecepatan Pulse Zoom secara bebas (0.3x - 6.0x)", "Adjust Pulse Zoom speed (0.3x - 6.0x)"),
    ("Buka Mode Advance 3D Stage & Blocking Payung (X / Y / Z)", "Open Advance 3D Stage & Blocking View (X / Y / Z)"),
    ("Mode Edit Canvas 2D Mapper + Live 3D langsung di Panggung Utama", "Live 2D Canvas Mapper + 3D Stage view"),
    ("Tampilkan 2D Canvas Mapper & Live 3D Stage berdampingan", "Split 2D Canvas Mapper & Live 3D Stage side-by-side"),
    ("Garis Jalur Kabel", "Show Wiring Guides"),
    ("Jangan tampilkan panduan ini saat startup", "Don't show this guide on startup"),
    ("Mulai Berkarya →", "Start Creating →"),
    ("▶ Video Tutorial", "▶ Video Tutorial"),
    ("✦ Highlight Fitur", "✦ Feature Highlights"),
    ("Memuat video...", "Loading video..."),
    ("Rentang Marking Pink (Start — End)", "Pink Render Range (Start — End)"),
    ("● No Device — Hubungkan MixTrix Controller via USB", "● No Device — Connect MixTrix Controller via USB"),
    ("Kedipkan LED unit untuk verifikasi fisik", "Blink unit LEDs for physical verification"),
    ("Ubah Nama Device / SSID unit ini", "Rename unit / Wi-Fi SSID"),
    ("Menunggu giliran decode RAM...", "Waiting for RAM decode queue..."),
    ("Membatalkan proses render & upload...", "Cancelling render & USB transfer..."),
    ("Membatalkan transfer Batch USB...", "Cancelling Batch USB transfer..."),
    ("Batch Render selesai!", "Batch Render complete!"),
    ("Batch Render dibatalkan / gagal.", "Batch Render cancelled / failed."),
    ("Pilih Target Controller untuk tiap Materi Track di atas, lalu klik 'Batch Render USB'.", "Assign a Target Controller to each track above, then click 'Batch Render USB'."),
    ("Pastikan MixTrix Controller terhubung ke PC menggunakan kabel data USB,\nkemudian klik tombol 'Scan Hardware' di bawah.", "Connect your MixTrix Controller via USB cable,\nthen click 'Scan Hardware' below."),
    ("Belum ada Marking aktif — buat lewat Tab 1 (Auto Beat Marking) atau langsung Generate di Tab 2.", "No markers yet — create beats in Tab 1 or generate directly in Tab 2."),
    ("Sumber Materi:", "Asset Source:"),
    ("Lipat / Buka Panel Media Deck", "Collapse / Expand Media Deck"),
    ("Aktif / Matikan Live 3D Stage Mini-Preview (Matikan di laptop spek rendah untuk ekstra FPS)", "Toggle Live 3D Mini-Preview (disable on low-spec laptops for higher FPS)"),
    ("Suara Musik dari Timeline Utama (Klik untuk Mute / Unmute)", "Timeline Audio Output (Click to Mute / Unmute)"),
    # Geometric & Interactive FX Inspector + Asset Library
    ("Bentuk:", "Shape:"),
    ("Kotak (Square)", "Square"),
    ("Segitiga (Triangle)", "Triangle"),
    ("Bulat (Circle)", "Circle"),
    ("Hexagon (Prism)", "Hexagon"),
    ("Mix Berubah-ubah", "Mixed Cycle"),
    ("Jumlah Echo:", "Echo Count:"),
    ("Kemiringan:", "Tilt Angle:"),
    ("Random Kemiringan per Gelombang", "Random Tilt per Wave"),
    ("Auto-Random Titik Sentuh", "Auto-Random Touch Origin"),
    ("Edit Warna (Recolor) & Speed →", "Edit Colors (Recolor) & Speed →"),
    ("Center", "Center"),
    ("Shockwave Kotak", "Square Shockwave"),
    ("Shockwave Segitiga", "Triangle Shockwave"),
    ("Shockwave Bulat", "Circle Shockwave"),
    ("Shockwave Hexagon", "Hexagon Shockwave"),
    ("Corner Laser X-Beam", "Corner Laser X-Beam"),
    ("Interactive Touch Ripple", "Interactive Touch Ripple"),
    ("Beat Geometric Reactor", "Beat Geometric Reactor"),
    # Client Showreel 3D Cinema & Auto-Master Failover
    ("Client Showreel 3D Cinema — Export Video", "Client Showreel 3D Cinema — Export Video"),
    ("Kamera 3D:", "3D Camera:"),
    ("Front Locked (Statis)", "Front Locked (Static)"),
    ("Cinema Orbit 360° (Keliling Panggung)", "Cinema Orbit 360° (Stage Orbit)"),
    ("Hero Dolly Push & Sweep (Masuk + Sapu)", "Hero Dolly Push & Sweep"),
    ("Stage Fly-By (Front → Iso → Side)", "Stage Fly-By (Front → Iso → Side)"),
    ("Beat-Reactive Cinema Punch", "Beat-Reactive Cinema Punch"),
    ("Turbo Fast Render Mode (2–3× Lebih Cepat)", "Turbo Fast Render Mode (2–3× Faster)"),
    ("Cinema Showreel Slate (Intro 2s + Bar 2.39:1)", "Cinema Showreel Slate (2s Intro + 2.39:1 Bars)"),
    ("Render Showreel...", "Render Showreel..."),
    ("Auto-Master (<300ms)", "Auto-Master (<300ms)"),
    ("Force Master", "Force Master"),
    ("Force Slave", "Force Slave"),
    # Stage Teleprompter & Upgraded 3D Render Showreel
    ("Stage Teleprompter — Monitor Latihan (F10)", "Stage Teleprompter — Rehearsal Monitor (F10)"),
    ("Render 3D Showreel — Client & Reels Export", "Render 3D Showreel — Client & Reels Export"),
    ("FORMAT VIDEO & VIRTUAL DRONE CAMERA", "VIDEO FORMAT & VIRTUAL DRONE CAMERA"),
    ("Format & Resolusi:", "Format & Resolution:"),
    ("Kamera Drone 3D:", "3D Drone Camera:"),
    ("TAMPILAN & BRANDING KLIEN", "OVERLAY & CLIENT BRANDING"),
    ("Cinema Opening Slate (Intro Judul 2 Detik + Bar 2.39:1)", "Cinema Opening Slate (2s Title Intro + 2.39:1 Bars)"),
    ("Tampilkan Nama Payung / Unit (Label)", "Show Umbrella / Unit Names (Labels)"),
    ("Tampilkan Watermark Judul Show & Timecode", "Show Title Watermark & Timecode"),
    ("Front Locked (Statis Depan)", "Front Locked (Static Front)"),
    ("Virtual Drone — Auto Director (Orbit → Crane → Zoom)", "Virtual Drone — Auto Director (Orbit → Crane → Zoom)"),
    ("Drone Crane Top-Down (Bird's-Eye View)", "Drone Crane Top-Down (Bird's-Eye View)"),
    # Additional UI labels across Timeline, Inspector, Devices, Upload & Canvas Pro
    ("Lipat", "Collapse"),
    ("Buka", "Expand"),
    ("Diam (Normal)", "Static (None)"),
    ("Merah Putih", "Red & White"),
    ("Mode Standard Simulator aktif.", "Standard 2D Simulator Mode active."),
    ("Klik di sini atau seret file audio (WAV / MP3) / video (MP4)", "Click here or drop an audio (WAV / MP3) or video (MP4) file"),
    ("Cek & Update FW", "Check & Update FW"),
    ("Ubah Nama / SSID", "Rename / SSID"),
    ("Password WiFi", "Wi-Fi Password"),
    ("Grup", "Group"),
    ("Tutup", "Close"),
    ("Siap", "Ready"),
    ("— Skip (Tidak dikirim) —", "— Skip (Do Not Send) —"),
]

_DYNAMIC_PHRASE_SUBS_EN = (
    ("Mengedit ", "Editing "),
    (" Klip Sekaligus (", " Clips Together ("),
    ("Penyimpanan Memory:", "Storage Memory:"),
    ("Siap (", "Ready ("),
    (" MB bebas)", " MB free)"),
    ("Status Bank:", "Bank Status:"),
    (": Kosong", ": Empty"),
    (">Kosong<", ">Empty<"),
    ("[Kosong]", "[Empty]"),
    ("Payung V1 • ", "Umbrella V1 • "),
    ("Kostum LED • ", "LED Costume • "),
    ("Baterai Realtime:", "Live Battery:"),
    ("Suhu Chip:", "Chip Temp:"),
    ("Tipe: Kostum LED", "Type: LED Costume"),
    ("Tipe: Payung V1", "Type: Umbrella V1"),
    ("Tipe: Payung", "Type: Umbrella"),
    ("Tipe: ", "Type: "),
    ("Total: ", "Total: "),
    (" Klip", " Clips"),
    (" klip", " clips"),
    ("Rentang: ", "Range: "),
    ("Hardware Terhubung:", "Connected Controller:"),
    ("LED Selection Bank P1 tampil normal", "P1 Bank Selection LED visible"),
    ("Siap Batch USB: ", "Batch USB Ready: "),
    (" controller terpilih", " controllers selected"),
    ("Bank 2 (Biru)", "Bank 2 (Blue)"),
    ("Bank 3 (Hijau)", "Bank 3 (Green)"),
    ("Advance 3D Stage & Blocking Mode AKTIF", "Advance 3D Stage & Blocking Mode ACTIVE"),
)


def _apply_dynamic_subs(txt: str, to_en: bool) -> str:
    if not txt or not to_en:
        return txt
    out = txt
    for id_sub, en_sub in _DYNAMIC_PHRASE_SUBS_EN:
        if id_sub in out:
            out = out.replace(id_sub, en_sub)
    return out


def _build_lookup(to_en: bool) -> dict:
    return {a: b for a, b in _TEXT_PAIRS} if to_en else {b: a for a, b in _TEXT_PAIRS}


def translate_widget_tree(root_widget: QWidget) -> None:
    """Applies current ID/EN dictionary across any QWidget/QDialog tree (labels, buttons, tabs, headers, tips)."""
    if root_widget is None:
        return
    en = (get_language() == "en")
    lmap = _build_lookup(en)

    wt = root_widget.windowTitle()
    if wt in lmap:
        root_widget.setWindowTitle(lmap[wt])

    tip = root_widget.toolTip()
    if tip in lmap:
        root_widget.setToolTip(lmap[tip])

    for cls_w in (QLabel, QPushButton, QCheckBox, QRadioButton):
        for w in root_widget.findChildren(cls_w):
            txt = w.text()
            if txt in lmap:
                w.setText(lmap[txt])
            elif en and txt:
                ntxt = _apply_dynamic_subs(txt, True)
                if ntxt != txt:
                    w.setText(ntxt)
            wtip = w.toolTip()
            if wtip in lmap:
                w.setToolTip(lmap[wtip])

    for cb in root_widget.findChildren(QComboBox):
        for i_c in range(cb.count()):
            it_txt = cb.itemText(i_c)
            if it_txt in lmap:
                cb.setItemText(i_c, lmap[it_txt])
            elif en and it_txt:
                nit = _apply_dynamic_subs(it_txt, True)
                if nit != it_txt:
                    cb.setItemText(i_c, nit)

    for gb in root_widget.findChildren(QGroupBox):
        t = gb.title()
        if t in lmap:
            gb.setTitle(lmap[t])

    for ed_cls in (QLineEdit, QTextEdit):
        for ed in root_widget.findChildren(ed_cls):
            ph = ed.placeholderText()
            if ph in lmap:
                ed.setPlaceholderText(lmap[ph])

    for tw in root_widget.findChildren(QTabWidget):
        for idx in range(tw.count()):
            tt = tw.tabText(idx)
            if tt in lmap:
                tw.setTabText(idx, lmap[tt])

    for tbl in root_widget.findChildren(QTableWidget):
        for c in range(tbl.columnCount()):
            it = tbl.horizontalHeaderItem(c)
            if it is not None and it.text() in lmap:
                it.setText(lmap[it.text()])

    for act in root_widget.findChildren(QAction):
        atxt = act.text()
        if atxt in lmap:
            act.setText(lmap[atxt])
        atip = act.toolTip()
        if atip in lmap:
            act.setToolTip(lmap[atip])

    for m in root_widget.findChildren(QMenu):
        mt = m.title()
        if mt in lmap:
            m.setTitle(lmap[mt])


class _LangAutoTranslator(QObject):
    """Automatically translates any QDialog or QMenu when shown so nothing stays untranslated."""

    def eventFilter(self, obj, event):
        if event is not None and event.type() == QEvent.Type.Show:
            if isinstance(obj, (QDialog, QMenu)):
                try:
                    translate_widget_tree(obj)
                except Exception:
                    pass
        return False


def _ensure_global_auto_translator() -> None:
    global _EVENT_FILTER_REF
    app = QApplication.instance()
    if app is not None and _EVENT_FILTER_REF is None:
        _EVENT_FILTER_REF = _LangAutoTranslator(app)
        app.installEventFilter(_EVENT_FILTER_REF)


def apply_language_to_main_window(mw) -> None:
    """Applies current ID/EN language live across MainWindow and all open dialogs."""
    _ensure_global_auto_translator()
    en = (get_language() == "en")
    tm = getattr(mw, "top_menu", None)
    if tm is not None:
        if hasattr(tm, "file_menu"): tm.file_menu.setTitle("File")
        if hasattr(tm, "media_menu"): tm.media_menu.setTitle("Media")
        if hasattr(tm, "edit_menu"): tm.edit_menu.setTitle("Edit")
        if hasattr(tm, "track_menu"): tm.track_menu.setTitle("Device")
        if hasattr(tm, "tools_menu"): tm.tools_menu.setTitle("Tools")
        if hasattr(tm, "help_menu"): tm.help_menu.setTitle("Help" if en else "Bantuan")

        if hasattr(tm, "act_new"): tm.act_new.setText("New Project" if en else "Project Baru")
        if hasattr(tm, "act_open"): tm.act_open.setText("Open Project..." if en else "Buka Project...")
        if hasattr(tm, "menu_recent"): tm.menu_recent.setTitle("Open Recent" if en else "Project Terakhir")
        if hasattr(tm, "menu_autosave"): tm.menu_autosave.setTitle("Open Autosave" if en else "Buka Autosave")
        if hasattr(tm, "act_import"): tm.act_import.setText("Import Project...")
        if hasattr(tm, "act_save"): tm.act_save.setText("Save" if en else "Simpan")
        if hasattr(tm, "act_save_as"): tm.act_save_as.setText("Save As..." if en else "Simpan Sebagai...")
        if hasattr(tm, "menu_export"): tm.menu_export.setTitle("Export" if en else "Ekspor")
        if hasattr(tm, "act_export_bundle"): tm.act_export_bundle.setText("Pack Portable Project (.mtcp)..." if en else "Pack Project Portabel (.mtcp)...")
        if hasattr(tm, "menu_templates"): tm.menu_templates.setTitle("Project Templates" if en else "Template Project")
        if hasattr(tm, "act_save_tpl"): tm.act_save_tpl.setText("Save Setup as Template..." if en else "Simpan Setup sebagai Template...")
        if hasattr(tm, "act_open_tpl"): tm.act_open_tpl.setText("Open from Template..." if en else "Buka dari Template...")
        if hasattr(tm, "act_export_sim_mp4"): tm.act_export_sim_mp4.setText("Export 2D Simulation (.mp4 + Audio)..." if en else "Export Simulasi 2D (.mp4 + Audio)...")
        if hasattr(tm, "act_export_sim_3d_mp4"): tm.act_export_sim_3d_mp4.setText("Export 3D Simulation (.mp4 + Audio)..." if en else "Export Simulasi 3D (.mp4 + Audio)...")

        if hasattr(tm, "act_add_image"): tm.act_add_image.setText("Add Image..." if en else "Tambah Gambar...")
        if hasattr(tm, "act_add_video"): tm.act_add_video.setText("Add Video..." if en else "Tambah Video...")
        if hasattr(tm, "act_media_img"): tm.act_media_img.setText("Import to Media Library..." if en else "Import ke Media Library...")
        if hasattr(tm, "act_media_audio"): tm.act_media_audio.setText("Import Audio (WAV/MP3/M4A)...")

        if hasattr(tm, "act_undo"): tm.act_undo.setText("Undo" if en else "Urungkan (Undo)")
        if hasattr(tm, "act_redo"): tm.act_redo.setText("Redo" if en else "Ulangi (Redo)")
        if hasattr(tm, "act_copy"): tm.act_copy.setText("Copy" if en else "Salin (Copy)")
        if hasattr(tm, "act_paste"): tm.act_paste.setText("Paste" if en else "Tempel (Paste)")
        if hasattr(tm, "act_select_all"): tm.act_select_all.setText("Select All" if en else "Pilih Semua")
        if hasattr(tm, "act_slice"): tm.act_slice.setText("Slice / Split Clip (S)" if en else "Potong Klip (S)")
        if hasattr(tm, "act_crop_right"): tm.act_crop_right.setText("Trim Right (W)" if en else "Pangkas Kanan (W)")
        if hasattr(tm, "act_crop_left"): tm.act_crop_left.setText("Trim Left (Q)" if en else "Pangkas Kiri (Q)")

        if hasattr(tm, "act_add_umbrella"): tm.act_add_umbrella.setText("Add LED Umbrella" if en else "Tambah Payung LED")
        if hasattr(tm, "act_add_umbrella_v1"): tm.act_add_umbrella_v1.setText("Add LED Umbrella V1" if en else "Tambah Payung V1")
        if hasattr(tm, "act_add_costume"): tm.act_add_costume.setText("Add LED Costume" if en else "Tambah Kostum LED")
        if hasattr(tm, "act_add_wand"): tm.act_add_wand.setText("Add LED Leviwand" if en else "Tambah Leviwand LED")
        if hasattr(tm, "act_dup_device"): tm.act_dup_device.setText("Duplicate Active Device" if en else "Duplikat Device Aktif")

        if hasattr(tm, "act_text_logo_gen"): tm.act_text_logo_gen.setText("Text / Countdown / Logo Studio..." if en else "Studio Teks / Countdown / Logo...")
        if hasattr(tm, "act_custom_presets"): tm.act_custom_presets.setText("My Preset Combos..." if en else "Preset Combo Saya...")
        if hasattr(tm, "act_show_mode"): tm.act_show_mode.setText("Show Mode — Fullscreen 3D (F11)" if en else "Show Mode — Layar Penuh 3D (F11)")
        if hasattr(tm, "act_canvas_mapping"): tm.act_canvas_mapping.setText("Multi-Device Canvas Studio [Owner Pro]..." if en else "Canvas Studio Multi-Device [Owner Pro]...")
        if hasattr(tm, "act_group_chaser"): tm.act_group_chaser.setText("Group Chaser / Wave FX..." if en else "Group Chaser / Efek Gelombang...")
        if hasattr(tm, "act_tools_upload"): tm.act_tools_upload.setText("Render to Controller Bank (U)..." if en else "Render ke Bank Controller (U)...")
        if hasattr(tm, "act_tools_assoc"): tm.act_tools_assoc.setText("Associate .mtcp Files in Windows" if en else "Asosiasikan File .mtcp ke Windows")

        if hasattr(tm, "act_help_tutorial"): tm.act_help_tutorial.setText("Quick Start & Tutorials..." if en else "Tutorial & Panduan Cepat...")
        if hasattr(tm, "act_help_features"): tm.act_help_features.setText("MixTrix Composer Features" if en else "Fitur MixTrix Composer")
        if hasattr(tm, "act_help_shortcuts"): tm.act_help_shortcuts.setText("Keyboard Shortcuts (F1)" if en else "Pintasan Keyboard (F1)")
        if hasattr(tm, "act_help_changelog"): tm.act_help_changelog.setText("Changelog & Releases" if en else "Riwayat Versi & Changelog")
        if hasattr(tm, "act_help_update"): tm.act_help_update.setText("Check for Updates..." if en else "Cek Update Otomatis...")
        if hasattr(tm, "menu_lang"): tm.menu_lang.setTitle("Language" if en else "Bahasa")
        if hasattr(tm, "act_lang_id"): tm.act_lang_id.setChecked(not en)
        if hasattr(tm, "act_lang_en"): tm.act_lang_en.setChecked(en)
        if hasattr(tm, "act_help_about"): tm.act_help_about.setText("About MixTrix Composer" if en else "Tentang MixTrix Composer")

    tb = getattr(mw, "timeline_toolbar", None)
    if tb is not None:
        if hasattr(tb, "btn_new_track"):
            tb.btn_new_track.setText("+ New Device" if en else "+ Device Baru")
        if hasattr(tb, "act_umbrella"):
            tb.act_umbrella.setText("Umbrella" if en else "Payung")
        if hasattr(tb, "act_umbrella_v1"):
            tb.act_umbrella_v1.setText("Umbrella V1" if en else "Payung V1")
        if hasattr(tb, "act_costume"):
            tb.act_costume.setText("LED Costume" if en else "Kostum LED")
        if hasattr(tb, "btn_automate_marking"):
            tb.btn_automate_marking.setText("Beat Sync" if en else "Sync Marking")
            tb.btn_automate_marking.setToolTip(
                "Auto-arrange clips along beat markers" if en else "Otomasi susun materi mengikuti titik marking beat"
            )
        if hasattr(tb, "btn_zoom_fit"):
            tb.btn_zoom_fit.setText("Fit")
            tb.btn_zoom_fit.setToolTip(
                "Fit entire timeline in view (Shift+Z)" if en else "Zoom Fit Semua Materi & Lagu dalam 1 Layar (Shift+Z)"
            )
        if hasattr(tb, "btn_canvas_pro"):
            tb.btn_canvas_pro.setText("Canvas Studio")
        if hasattr(tb, "chk_cursor_guide"):
            tb.chk_cursor_guide.setText("Guide" if en else "Garis Bantu")
        if hasattr(tb, "chk_follow_pink"):
            tb.chk_follow_pink.setText("Follow Pink" if en else "Ikuti Pink")

    al = getattr(mw, "asset_library", None)
    if al is not None:
        if hasattr(al, "search_images"):
            al.search_images.setPlaceholderText("Search Default Images..." if en else "Cari Preset Gambar...")
        if hasattr(al, "search_my_media"):
            al.search_my_media.setPlaceholderText("Search My Media..." if en else "Cari Media Saya...")
        if hasattr(al, "search_anim"):
            al.search_anim.setPlaceholderText("Search Animations..." if en else "Cari Animasi (.gif, .bin)...")
        if hasattr(al, "tab_widget") and al.tab_widget.count() >= 6:
            al.tab_widget.setTabText(0, "Images" if en else "Gambar")
            al.tab_widget.setTabText(1, "Media")
            al.tab_widget.setTabText(2, "Colors" if en else "Warna")
            al.tab_widget.setTabText(3, "Anim")
            al.tab_widget.setTabText(4, "Fav")
            al.tab_widget.setTabText(5, "Preset")

    sim = getattr(mw, "simulator", None)
    adv = getattr(sim, "advance_stage", None) if sim is not None else None
    if adv is not None:
        if hasattr(adv, "btn_labels"): adv.btn_labels.setText("Labels" if en else "Label")
        if hasattr(adv, "btn_mirror"): adv.btn_mirror.setText("Mirror" if en else "Cermin")
        if hasattr(adv, "btn_lock_rot"): adv.btn_lock_rot.setText("Lock" if en else "Kunci")
        if hasattr(adv, "btn_depth_drag"): adv.btn_depth_drag.setText("Depth" if en else "Kedalaman")
        if hasattr(adv, "btn_face_up"): adv.btn_face_up.setText("Up" if en else "Atas")
        if hasattr(adv, "btn_face_front"): adv.btn_face_front.setText("Front" if en else "Depan")
        if hasattr(adv, "btn_add_blocking"): adv.btn_add_blocking.setText("+ Blocking")
        if hasattr(adv, "btn_export_3d"): adv.btn_export_3d.setText("Export 3D")
        if hasattr(adv, "btn_unlink_devices"): adv.btn_unlink_devices.setText("Unlink" if en else "Lepas Link")
        adv._refresh_squad_bar()
        adv._reposition_overlays()

    insp = getattr(mw, "inspector", None)
    if insp is not None:
        sec_map = {
            "sec_audio": ("Musik Audio (WAV / MP3)", "Audio Music (WAV / MP3 / M4A)"),
            "sec_video": ("Video Referensi (MP4)", "Reference Video (MP4)"),
            "sec_creative": ("Auto Beat & Marking", "Auto Beat & Marking"),
            "sec_text": ("Pengaturan Teks", "Text Settings"),
            "sec_image_anim": ("Animasi Gambar (Motion)", "Image Animation (Motion)"),
            "sec_geo_fx": ("Geometris & Efek Interaktif", "Geometric & Interactive FX"),
            "sec_sizing": ("Ukuran & Skala", "Sizing & Scale"),
            "sec_transform": ("Transformasi", "Transformations"),
            "sec_colors_speed": ("Warna & Kecepatan", "Colors & Speed"),
            "sec_adjust": ("Penyesuaian & FX", "Adjustments & FX"),
        }
        for attr, (id_t, en_t) in sec_map.items():
            sec = getattr(insp, attr, None)
            if sec is not None and hasattr(sec, "title_text"):
                sec.title_text = en_t if en else id_t
                sec._update_header()
        if hasattr(insp, "lbl_empty"):
            if en:
                insp.lbl_empty.setText(
                    "<div style='text-align: center; padding: 14px 8px;'>"
                    "<div style='color: #dce6f7; font-size: 13px; font-weight: 700;'>No element selected</div>"
                    "<div style='color: #6f81a1; font-size: 10.5px; margin-top: 6px; line-height: 145%;'>"
                    "Select a device, track, or clip in the timeline<br>to edit properties."
                    "</div></div>"
                )
            else:
                insp.lbl_empty.setText(
                    "<div style='text-align: center; padding: 14px 8px;'>"
                    "<div style='color: #dce6f7; font-size: 13px; font-weight: 700;'>Belum ada materi dipilih</div>"
                    "<div style='color: #6f81a1; font-size: 10.5px; margin-top: 6px; line-height: 145%;'>"
                    "Pilih device, track, atau klip di timeline<br>untuk mengatur properti."
                    "</div></div>"
                )
        if hasattr(insp, "lbl_geo_pad") and getattr(insp, "current_clip", None) is not None:
            c = insp.current_clip
            insp.lbl_geo_pad.setText(
                insp._format_geo_pad_text(
                    float(getattr(c, "geo_center_x", 0.5)),
                    float(getattr(c, "geo_center_y", 0.5)),
                )
            )

    # Translate full MainWindow tree and any open dialogs
    translate_widget_tree(mw)
    app = QApplication.instance()
    if app is not None:
        for tlw in app.topLevelWidgets():
            if tlw is not mw:
                translate_widget_tree(tlw)

    if hasattr(mw, "status_bar"):
        mw.status_bar.show_message(
            "Language switched to English" if en else "Bahasa diubah ke Bahasa Indonesia"
        )
