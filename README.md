# LabAriev Engineering Harness

Harness verifikasi untuk Codex CLI pada Ubuntu WSL. Paket ini menyediakan enam agen, dua belas skill, satu server MCP STDIO, dan templat onboarding.

## Pemasangan global

Siapkan Python 3.11+, uv, dan Codex CLI. Tidak perlu sudo. Pilih satu mode. Standalone memasang skill ke `~/.agents/skills` dan mendaftarkan satu server MCP. Plugin memuat skill dan server yang sama melalui marketplace lokal. Kedua mode memasang agen di `$CODEX_HOME/agents` dan menambahkan blok bertanda ke `$CODEX_HOME/AGENTS.md`. Default `CODEX_HOME` adalah `~/.codex`.

```bash
./install.sh --dry-run
./install.sh
```

```bash
./install.sh --dry-run --mode plugin
./install.sh --mode plugin
```

Gunakan `--offline` bila dependensi sudah ada di cache uv. Untuk uji coba, gunakan `--codex-home /path/test-codex --skills-dir /path/test-skills` dan jalankan Codex dengan home yang sesuai. Pengulangan instalasi dengan parameter identik memverifikasi kepemilikan aset dan registrasi yang sudah ada. Installer mempertahankan nilai konfigurasi serta registrasi MCP lain dan mencetak lokasi backup privat.

## Workspace dan trust

Jalankan sekali untuk setiap proyek yang sudah Anda tinjau. Setting trust Codex dan trust LabAriev dikelola masing-masing. Administrator workspace LabAriev adalah perintah terminal yang dijalankan manusia. MCP tidak menyediakan tool untuk mengubah trust atau menyetujui perintah.

```bash
~/labariev-harness/workspace.sh trust ~/projects/project-a
~/labariev-harness/workspace.sh trust ~/projects/project-b

cd ~/projects/project-a
codex
```

Di terminal lain:

```bash
cd ~/projects/project-b
codex
```

Saat startup server, LabAriev memilih root Git terdekat dari direktori kerja proses MCP. Deteksi memakai penanda Git tanpa menjalankan perintah Git di host. Untuk proyek non-Git, trust direktori proyek dan buka Codex tepat dari direktori itu. Jalankan `inspect_project` untuk memeriksa root yang terikat. Gunakan `$project-bootstrap` untuk meninjau instruksi lokal, memetakan arsitektur, menginisialisasi konfigurasi `.labariev`, dan mengusulkan quality gate.

Pada Codex CLI 0.172.0, permintaan inventaris MCP global dapat memulai subprocess dari `CODEX_HOME`, sedangkan MCP milik thread menggunakan direktori thread. Proses tanpa workspace yang sah tetap menyediakan handshake, dan `inspect_project` mengembalikan `workspace: null` beserta alasan. Jika klien Anda memasok direktori yang berbeda, gunakan binding eksplisit untuk satu invocation CLI:

```bash
LABARIEV_SESSION_WORKSPACE="$HOME/projects/project-b" codex -C "$HOME/projects/project-b"
```

Binding eksplisit tetap memerlukan trust. Jika subprocess dimulai di dalam `CODEX_HOME`, binding eksplisit menentukan proyek. Jika subprocess dimulai di direktori proyek, binding eksplisit harus cocok dengan root yang terdeteksi. Gunakan satu invocation per proyek saat memakai variabel tersebut. Mode kompatibilitas `./install.sh --workspace /path/to/project` mengikat semua sesi ke satu root yang secara eksplisit dipilih saat pemasangan.

Trust disimpan di direktori privat `$CODEX_HOME/labariev-workspaces` di luar proyek, berdasarkan path kanonis dan identitas direktori. Root filesystem, home, dan workspace yang mencakup penyimpanan trust ditolak. Path MCP dibuka relatif terhadap descriptor workspace dengan pemeriksaan symlink, traversal, tipe berkas, dan hard link. Setiap proses memegang satu workspace dan laporan tersimpan sementara di proses itu. Cabut trust dengan `workspace.sh revoke /path/to/project`. Buka ulang Codex setelah trust baru diberikan atau setelah root dipindahkan.

## Persetujuan quality gate

Gate bawaan seperti `architecture` dan `statechart` tersedia langsung. Untuk gate perintah, deklarasikan array `argv` dengan executable yang didukung serta daftar input tambahan bila diperlukan.

```json
{
  "contract": {
    "kind": "command",
    "argv": ["python3", "-I", "scripts/check_contract.py"],
    "review_files": ["config/contract.json"],
    "timeout": 15
  }
}
```

1. Panggil `list_quality_gates`. Tinjau `command`, definisi gate, dan `review_inputs`. Tinjau juga script, hook, dan konfigurasi yang dimuat secara tidak langsung. Daftarkan input tidak langsung itu di `review_files`.
2. Setelah meninjau, jalankan `~/labariev-harness/workspace.sh approve /path/to/project DIGEST`. Untuk status Git, gunakan digest yang dikembalikan oleh `get_changed_files` ketika masih diblokir.
3. Jalankan `run_quality_gate` atau `run_verification`. Gunakan ID hasil untuk mengambil laporan atau memeriksa acceptance criteria pada sesi yang sama.
4. Bila definisi atau input berubah, tinjau digest baru. Cabut satu digest dengan `workspace.sh unapprove /path/to/project DIGEST`. Sesi yang sudah terikat membaca persetujuan terbaru setiap kali tool dipanggil.

Digest mencakup identitas workspace, definisi gate, argv efektif, dan hash berkas yang ditinjau. Harness juga melacak berkas yang disebut melalui argumen relatif dan konfigurasi umum seperti `package.json`, `pyproject.toml`, dan `go.mod`. Persetujuan lama dari versi fixed sebelum perubahan ini perlu ditinjau ulang. Untuk pengembangan manual, launcher tetap menerima opsi `--workspace` dan `--approve DIGEST`.

## Pemecahan masalah dan rollback

- `workspace: null` berarti proses belum terikat. Periksa direktori thread, tanda symlink, dan trust. Untuk proyek non-Git jalankan dari root yang didaftarkan atau gunakan binding eksplisit.
- `Blocked` dapat berarti digest belum disetujui, input tidak dapat dibaca, timeout, atau Bubblewrap gagal. Gate berbasis proses membutuhkan Linux namespace, Bubblewrap dengan `--ro-bind-fd`, dan `libseccomp.so.2`. Harness memasang workspace read-only, menggunakan lingkungan dan `/tmp` terbatas, serta membatasi akses jaringan.
- Jika `AGENTS.override.md` aktif atau nama komponen sudah dipakai, installer berhenti untuk menjaga konfigurasi yang ada. Tinjau konflik sebelum menjalankan installer lagi.
- Untuk rollback, jalankan `./uninstall.sh --dry-run` lalu `./uninstall.sh` dengan `--codex-home` yang sama jika dipakai. Uninstaller menjaga instruksi di luar blok LabAriev dan menolak menghapus aset yang telah diubah. Backup privat dan catatan trust disimpan. Bila registrasi gagal, installer memulihkan konfigurasi. Untuk pemulihan manual, bandingkan backup dengan konfigurasi saat ini agar perubahan lain tetap terjaga.
- Jika masih memakai pemasangan fixed dari versi lama, lakukan satu kali uninstall dengan skrip versi lama sebelum memasang versi global. Perpindahan proyek dan perubahan persetujuan setelah itu cukup dilakukan dengan trust dan approval per proyek.

## Batasan

- Binding otomatis bergantung pada direktori kerja proses MCP per thread di klien Codex. Gunakan binding eksplisit pada CLI jika perlu. Tutup sesi lama saat berpindah proyek melalui klien yang memakai ulang proses yang sama.
- Harness tidak menghitung seluruh graf dependensi perintah. Isi `review_files` untuk input material tambahan, dengan batas 64 berkas per gate dan 128 KiB per berkas. Hindari mengubah input saat gate berjalan. Runner menjalankan worktree live yang dipasang read-only.
- Build yang perlu menulis ke proyek, mengakses layanan lokal, atau menggunakan jaringan memerlukan alur verifikasi terpisah yang sesuai dengan kebijakan Codex.

Lihat templat serta rincian keamanan runner. [Templat proyek](marketplace/plugins/labariev-engineering/templates) · [Arsitektur](docs/ARCHITECTURE.md) · [Panduan global](docs/GLOBAL_AGENTS.md).
