# Arsitektur LabAriev

Sesi Codex memuat instruksi global, agen peran, dan skill. Inner loop memakai
alat repo untuk perubahan dan pemeriksaan. MCP memberi inspeksi workspace dan
laporan yang dapat dirujuk menurut ID. Runtime menggunakan Playwright yang sudah
terpasang atau runner proyek pada lingkungan lokal.

```mermaid
flowchart LR
    C[Codex CLI] --> S[Skill inner-loop]
    S --> A[Agen sesuai kebutuhan]
    S --> M[MCP STDIO]
    M --> W[Workspace terpilih]
    M --> R[Laporan dalam memori]
    M --> B[Gate proses terisolasi]
    S --> P[Runner dan aplikasi lokal]
```

## Workspace dan data

Server memilih proyek dari direktori kerja thread Codex atau binding eksplisit dan memeriksa trust privat. Mode fixed mengikat path yang dipilih operator. Server memegang descriptor
direktori dan membuka berkas relatif dengan `O_NOFOLLOW` di setiap komponen.
Pembacaan menolak path absolut, traversal, symlink, hard link, perangkat dan FIFO.
Tool dokumen hanya membaca nama yang sudah ditentukan. File dibatasi 128 KiB.
Pilih workspace tanpa data sensitif. Hasil dan nama file repo adalah masukan tak
tepercaya dan bisa berisi instruksi atau isi sensitif.

Gate internal hanya memeriksa data. Gate eksternal memakai allowlist executable
`/usr/bin`, argv berupa array, dan digest atas identitas workspace, definisi
gate, argv, dan isi berkas yang ditinjau. Perubahan input tersebut memerlukan
persetujuan baru. Gunakan `review_files` untuk mencakup script, hook, filter,
plugin, atau konfigurasi yang dimuat secara transitif. `get_changed_files`
meminta persetujuan untuk Git status dan mencakup konfigurasi Git lokal bila
tersedia. Trust dan persetujuan diubah lewat CLI manusia di luar workspace.

Bubblewrap memasang workspace read-only, menyediakan `/tmp` sementara berkapasitas 64 MiB, membuat
namespace baru, memblokir user namespace lanjutan, dan menjalankan argv dengan
environment minimal. Libseccomp memblokir socket dan koneksi, termasuk akses
ke Unix socket workspace, serta pembukaan io_uring. Direktori rumah host dan
socket agen tidak diteruskan. Workspace yang memuat mount dengan data sensitif
atau kode tak tepercaya berada di luar model penggunaan. Gunakan hanya gate dan
workspace yang sudah ditinjau. CPU dan kuota proses dibagi dengan host. Gunakan lingkungan terpisah untuk kode yang belum ditinjau. Pemasangan Bubblewrap yang kekurangan dukungan
namespace atau opsi fd menghasilkan Blocked. Server tidak beralih ke runner host.

## Bukti

Satu laporan menyimpan workspace, waktu UTC, gate, status, argv ketika runner
dipanggil, kode keluar ketika tersedia, dan output maksimal 8 KiB per gate.
Durasi tiap command maksimal 60 detik. Satu rangkaian punya anggaran 90 detik.
Tool menyimpan 16 laporan terakhir selama proses server hidup.

- **Passed** berarti pemeriksaan yang dirujuk lulus.
- **Failed** berarti pemeriksaan menghasilkan pelanggaran atau exit nonzero.
- **Blocked** berarti pemeriksaan terhambat konfigurasi, izin, timeout, limit output,
  atau isolasi yang tidak tersedia.
- **Skipped** berarti gate dinonaktifkan secara eksplisit.
- **Not executed** berarti gate tidak termasuk dalam laporan atau anggaran habis.

Kriteria dengan gate mengambil status gate pada laporan yang dipilih. Perubahan
definisi kriteria setelah run membutuhkan laporan baru. Kriteria tanpa gate
memerlukan bukti manual. Laporan merekam pengamatan pada waktu eksekusi. Jalankan
ulang setelah perubahan pada sumber, gate, atau lingkungan. Simpan laporan
penting di luar proses dan catat revisi atau fingerprint diff.

## Kepemilikan pemasangan

Mode standalone mendaftarkan satu MCP global dan dua belas skill ke direktori
skill pengguna. Mode plugin mendaftarkan marketplace dan plugin, lalu memuat
MCP dan skill dari paket. Keduanya memasang enam TOML peran secara terpisah.
Pemasangan mencadangkan config dan instruksi secara privat dan melacak file
milik harness. Penghapusan berhenti jika aset instalasi telah diedit. Pilih satu
mode per konfigurasi. Setiap proses MCP mengikat satu workspace. Instruksi role dan skill bergantung
pada kebijakan sandbox serta approval sesi induk.
