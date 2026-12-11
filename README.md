# 📱 Android VM (Cloud Phone)

Emulator Android self-hosted yang berjalan di Docker dan bisa dikendalikan lewat browser. Cocok untuk testing aplikasi, menjalankan aplikasi Android tanpa HP fisik, atau sekadar punya "HP virtual" di server.

> Berbasis project [0xN404T/cloud-phone](https://github.com/0xN404T/cloud-phone) (MIT) dengan banyak perbaikan: web viewer diganti ke noVNC, tampilan portrait 1080p, dan toolbar kontrol Android yang bisa dipakai dari HP maupun PC.

---

## ✨ Fitur

- **Android 13 (x86_64)** berjalan di emulator Android SDK dengan akselerasi **KVM**.
- **Tampilan portrait 1080×1920 @ 420dpi** (bisa diubah lewat `.env`).
- **Web UI di browser** (noVNC) dengan toolbar:
  - ⛶ Fullscreen
  - ⤢ Fit / ukuran asli (1:1)
  - ⌨ Kirim teks ke Android
  - ◀ Back, ⌂ Home, ▢ Recents
  - ⏻ Power, 🔊 / 🔉 Volume
  - ✕ Sembunyikan toolbar
- **ADB remote** (port 5555, default hanya localhost).
- **Root** (`adb root`, image google_apis) dan dukungan Magisk dari base project.
- **Google Play Store** via MicroG (opsional, `GAPPS_ENABLED=true`).
- **Data persisten** di `./data` (aplikasi, akun, dan file Android tidak hilang saat container restart).
- **VNC fallback** (port 6080, default hanya localhost).

---

## 🏗️ Arsitektur

```
Browser (HP / PC)
      │  HTTPS (proxy domain, opsional sign-in)
      ▼
┌─────────────────────────────────────────────────────────────┐
│ Docker network (cloud-phone-net)                             │
│                                                              │
│  ┌──────────────────────┐        ┌─────────────────────────┐ │
│  │ web-interface        │  6080  │ cloud-phone             │ │
│  │ python + noVNC       ├───────►│ Android emulator        │ │
│  │ - serve UI           │        │ - adb server :5037      │ │
│  │ - proxy VNC (WS)     │  5038  │ - emulator adb :5555    │ │
│  │ - API kontrol (adb)  ├───────►│ - Xvfb :99 + x11vnc     │ │
│  └──────────────────────┘        └─────────────────────────┘ │
│           │ :8000                        │ :5555  :6080       │
└───────────┼──────────────────────────────┼───────────────────┘
            ▼                              ▼
        Port web                  ADB / VNC (localhost saja)
```

- **cloud-phone** (`Dockerfile`, `start-emulator.sh`): menjalankan Android emulator di layar virtual Xvfb, `x11vnc` sebagai server VNC, dan `adb`.
- **web-interface** (`Dockerfile.scrcpy-web`, `webui/`): server Python kecil yang menyajikan UI noVNC, mem-proxy WebSocket VNC, dan menyediakan API kontrol Android (`/api/key`, `/api/text`) lewat adb.

---

## 📋 Kebutuhan

| Komponen | Minimum | Rekomendasi |
|---|---|---|
| CPU | 2 core | 4 core |
| RAM | 4 GB | 8 GB+ |
| Disk | 20 GB | 50 GB+ |
| OS | Linux (Ubuntu/Debian) | Ubuntu 22.04/24.04 |
| Docker | Docker Engine + Compose v2 | terbaru |
| Virtualisasi | **Wajib KVM** | KVM + nested virtualization |

Cek dukungan KVM:

```bash
egrep -c '(vmx|svm)' /proc/cpuinfo   # hasil > 0 = didukung
ls -l /dev/kvm                     # harus ada
```

> Di VPS tanpa KVM, emulator akan sangat lambat atau tidak jalan. Beberapa VPS (atau VM di dalam VM) mendukung nested virtualization.

---

## 🚀 Instalasi

### 1. Clone repository

```bash
git clone https://github.com/FmcStore/android-vm.git
cd android-vm
```

### 2. Siapkan konfigurasi

```bash
cp .env.example .env
nano .env
```

Minimal ubah password:

```env
AUTH_PASSWORD=ganti-dengan-password-kuat
WEB_PASSWORD=ganti-dengan-password-kuat
```

> Generate password kuat: `openssl rand -hex 16`

### 3. Build dan jalankan

```bash
docker compose up -d --build
```

Build pertama mengunduh Android SDK + system image (beberapa GB) dan bisa memakan 10–30 menit tergantung koneksi.

### 4. Tunggu Android boot

Boot pertama (cold boot) butuh **5–15 menit**. Pantau:

```bash
docker compose logs -f cloud-phone
```

Tunggu sampai muncul `✅ Emulator booted successfully!` dan container berstatus `healthy`.

### 5. Buka web UI

- Lokal: **http://localhost:8000**
- Server dengan domain (mis. boxd/VPS): **https://domain-kamu** → diteruskan ke port 8000

Kamu akan melihat layar Android di browser. Klik di layar = sentuhan, drag = geser.

---

## ⚙️ Konfigurasi (`.env`)

| Variabel | Default | Keterangan |
|---|---|---|
| `SCREEN_RESOLUTION` | `1080x1920` | Resolusi layar emulator (portrait/landscape) |
| `SCREEN_DENSITY` | `420` | DPI layar (420 ≈ HP 1080p) |
| `RAM_SIZE` | `4096` | RAM emulator dalam **MB** |
| `ROOT_ENABLED` | `true` | Aktifkan root (`adb root`) |
| `GAPPS_ENABLED` | `true` | Google services via MicroG |
| `ARM_TRANSLATION` | `true` | Dukungan aplikasi ARM64 di x86_64 |
| `AUTH_ENABLED` | `true` | Autentikasi (base project) |
| `AUTH_PASSWORD` | – | **Ganti!** |
| `WEB_PASSWORD` | – | **Ganti!** |
| `WEB_PORT` | `8000` | Port web UI di host |
| `ADB_PORT` | `5555` | Port ADB (dipublish ke 127.0.0.1) |
| `VNC_PORT` | `6080` | Port VNC (dipublish ke 127.0.0.1) |
| `BOOT_TIMEOUT` | `600` | Batas waktu boot emulator (detik) |
| `VIDEO_BITRATE` | `8000000` | Bitrate (tidak dipakai di noVNC) |
| `TIMEZONE` | `Asia/Jakarta` | Zona waktu emulator |
| `AUTO_BACKUP` | `false` | Backup otomatis via cron (butuh paket cron) |
| `DEBUG` | `false` | Log debug |

> Setelah mengubah `.env`: `docker compose up -d --force-recreate cloud-phone`

---

## 🖥️ Menggunakan Web UI

| Tombol | Fungsi |
|---|---|
| ⛶ | Masuk/keluar fullscreen (di Android Chrome; di iOS memakai mode fallback) |
| ⤢ | Toggle fit-to-screen ↔ ukuran asli |
| ⌨ | Buka kolom teks: ketik lalu **Kirim** untuk mengetik ke Android |
| ◀ ⌂ ▢ | Back / Home / Recent apps |
| ⏻ | Power (kunci/nyalakan layar) |
| 🔊 🔉 | Volume naik / turun |
| ✕ | Sembunyikan toolbar (tombol ☰ muncul di kiri bawah untuk memunculkannya lagi) |

Catatan: tombol-tombol dikirim lewat **adb**, jadi tetap berfungsi walaupun input keyboard lewat VNC tidak didukung. Untuk mengetik di aplikasi, tap dulu kolom input di Android, lalu pakai tombol ⌨ atau keyboard on-screen Android.

---

## 📡 ADB Remote

ADB dipublish ke `127.0.0.1:5555` di host. Dari server yang sama:

```bash
adb connect localhost:5555
adb devices
adb shell            # masuk shell Android
adb install app.apk  # install APK
adb push file /sdcard/
adb pull /sdcard/file .
```

Untuk akses dari komputer lain, pakai SSH tunnel:

```bash
ssh -L 5555:localhost:5555 user@server
adb connect localhost:5555
```

Atau ubah binding di `docker-compose.yml` (hati-hati: ADB tanpa autentikasi = akses penuh ke Android).

---

## 🐳 Perintah Docker

```bash
docker compose up -d            # start
docker compose down             # stop
docker compose restart          # restart
docker compose ps               # status
docker compose logs -f          # log
docker compose exec cloud-phone bash   # shell ke container emulator

# Recreate setelah ubah .env
docker compose up -d --force-recreate cloud-phone
```

---

## 💾 Backup & Snapshot

Data emulator tersimpan di `./data` pada host. Backup manual:

```bash
# Hentikan dulu agar konsisten
docker compose stop cloud-phone
tar czf cloud-phone-backup-$(date +%F).tar.gz data/
docker compose start cloud-phone
```

Script bawaan di container:

```bash
docker compose exec cloud-phone /opt/scripts/backup.sh
docker compose exec cloud-phone /opt/scripts/snapshot.sh create "snap1"
docker compose exec cloud-phone /opt/scripts/snapshot.sh list
```

---

## 🔧 Troubleshooting

| Gejala | Solusi |
|---|---|
| Emulator tidak mau start / lambat sekali | Cek `/dev/kvm` ada dan `egrep -c '(vmx\|svm)' /proc/cpuinfo` > 0 |
| `Running multiple emulators with the same AVD` | Lock AVD tertinggal; sudah ditangani otomatis di `start-emulator.sh` (hapus `*.lock`). Kalau manual: `rm -f data/android.avd/*.lock` lalu restart |
| Web UI stuck di **"Menghubungkan…"** | Pastikan `x11vnc` jalan dengan `-shared` (sudah default). Reload halaman; halaman punya auto-reconnect + watchdog 10 detik |
| Web UI **"Disconnected"** | Koneksi putus (container restart / jaringan). Halaman akan menyambung ulang otomatis, atau reload |
| `adb: command not found` di log | PATH image; sudah diperbaiki di `start-emulator.sh` |
| Boot lebih dari 15 menit | Naikkan `BOOT_TIMEOUT`, pastikan RAM host cukup (`free -h`) |
| Performa lambat | Naikkan RAM (`RAM_SIZE`) dan pastikan KVM aktif; emulator di dalam VM (nested) memang lebih lambat |
| Layar kecil di HP | Putar HP, pakai tombol fullscreen ⛶, atau ubah `SCREEN_RESOLUTION` |

---

## 🔒 Keamanan

- **Jangan expose port ADB (5555) atau VNC (6080) ke internet.** Di project ini keduanya hanya di-bind ke `127.0.0.1`.
- Web UI (port 8000) tidak punya login sendiri. Kalau server punya domain publik:
  - Pakai sign-in proxy (mis. `boxd machine proxy set-auth --auth=on`), atau
  - Taruh di belakang reverse proxy dengan autentikasi (nginx basic auth, Cloudflare Access, dll), atau
  - Firewall port 8000.
- Ganti semua password default di `.env`.
- Jangan pakai emulator ini untuk data sensitif (banking, email utama) tanpa proteksi tambahan.

---

## 📁 Struktur Project

```
├── Dockerfile               # image emulator Android (SDK, emulator, Xvfb, x11vnc)
├── Dockerfile.scrcpy-web    # image web UI (python + noVNC + adb)
├── docker-compose.yml       # orkestrasi 2 container
├── .env.example             # contoh konfigurasi
├── start-emulator.sh        # jalankan Xvfb, x11vnc, emulator, tunggu boot
├── first-boot.sh            # setup awal (AVD, dsb.)
├── health-check.sh          # healthcheck container
├── backup.sh / restore.sh / snapshot.sh
├── webui/
│   ├── server.py            # HTTP + WebSocket proxy VNC + API kontrol adb
│   └── index.html           # viewer noVNC + toolbar mobile/PC
├── monitoring/              # contoh Prometheus + Grafana (opsional)
├── docs/
└── data/                    # (tidak di-commit) data Android persisten
```

---

## 🙏 Kredit

- [0xN404T/cloud-phone](https://github.com/0xN404T/cloud-phone) — base project (MIT).
- [noVNC](https://github.com/novnc/noVNC) — web VNC client.
- [Android Emulator / Android SDK](https://developer.android.com/studio/emulator) by Google.
- [Xvfb](https://www.x.org/) & [x11vnc](https://github.com/LibVNC/x11vnc) — display virtual & VNC server.
- [MicroG](https://microg.org/) & [Magisk](https://github.com/topjohnwu/Magisk).

---

## 📄 Lisensi

MIT License — lihat [LICENSE](LICENSE).
