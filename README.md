# LabAriev Engineering Harness

Harness verifikasi lokal untuk Codex CLI di Ubuntu WSL. Paket ini memuat enam
agen, sebelas skill, satu MCP Python STDIO, template onboarding dan proyek
contoh. Baca [arsitektur](docs/ARCHITECTURE.md), [analisis referensi](docs/REFERENCE_ANALYSIS.md)
dan [usulan instruksi global](docs/GLOBAL_AGENTS.md) sebelum pemasangan.

## Pemasangan

Memerlukan Python 3.11+, uv dan Codex CLI. Pemasangan lokal diuji pada Codex
CLI 0.172.0. Gate proses memerlukan sebuah Bubblewrap yang mendukung
`--ro-bind-fd`, namespace Linux, dan `libseccomp.so.2`. Gate internal dapat
dipakai selama MCP aktif sekalipun gate proses berstatus Blocked.

Jalankan preview dan tinjau perubahan serta strategi backup sebelum memasang.

```bash
./install.sh --dry-run --workspace "$(realpath example)"
./install.sh --dry-run --mode plugin --workspace "$(realpath example)"
```

Setelah menyetujui pemasangan, jalankan salah satu perintah berikut.

```bash
./install.sh --workspace "$(realpath example)"
./install.sh --mode plugin --workspace "$(realpath example)"
```

Standalone adalah mode bawaan. Mode plugin memakai `codex plugin marketplace add`
dan `codex plugin add` dengan paket lokal, sedangkan standalone memakai `codex mcp add`.
Paket dari source tree memakai nama executable `labariev-harness` sebagai
kontrak untuk distribusi manual. Installer mode plugin menggantinya dengan
interpreter dan entry point absolut dari instalasi terkelola, serta workspace
yang dipilih. Mode ini memuat satu server dari plugin. Agen tetap berada di
`$CODEX_HOME/agents`.

Installer menambahkan blok bertanda ke `$CODEX_HOME/AGENTS.md` dan
mencadangkan konfigurasi serta instruksi yang ada ke direktori privat yang
dicetak di terminal. Pertahankan direktori backup dan ownership record.
Gunakan `--codex-home` dan `--skills-dir` untuk mengisolasi uji coba. `--offline`
memakai dependensi yang sudah ada di cache uv. Tutup sesi Codex lain yang
sedang mengubah konfigurasi saat melakukan pemasangan atau pelepasan.

Untuk normal rollback, jalankan `./uninstall.sh --dry-run` lalu
`./uninstall.sh` dengan lokasi yang sama. Perubahan instruksi di luar blok
harness dipertahankan. Installer memulihkan file konfigurasi saat registrasi
gagal. Untuk pemulihan manual setelah kegagalan yang tidak tertangani,
bandingkan config dan AGENTS.md dengan salinan privat. Salin kembali hanya
bagian yang perlu dipulihkan jika sudah ada perubahan baru. Backup disimpan
setelah uninstall.

## Bukti dan persetujuan

Mulai dengan `inspect_project` dan `list_quality_gates`. Gate internal
`statechart` dan `architecture` langsung tersedia. Tinjau argv dan kode yang
dipanggil gate command. Persetujuan manusia diberikan sebagai argumen startup
`--approve DIGEST`, yang bisa diteruskan oleh installer. Untuk mengubah
workspace, mode, atau daftar persetujuan, lakukan uninstall dan pasang ulang
dengan opsi baru. Untuk pengembangan langsung, jalankan launcher di bawah
dengan `--approve DIGEST` sebanyak yang diperlukan. Jangan menaruh token atau
parameter rahasia di argv maupun konfigurasi proyek.

```bash
bundle=marketplace/plugins/labariev-engineering
uv sync --locked --project "$bundle"
"$bundle/launch.sh" --workspace "$(realpath example)"
"$bundle/.venv/bin/python" -B -m unittest discover -s tests -v
LABARIEV_TEST_BWRAP=1 "$bundle/.venv/bin/python" -B -m unittest discover -s tests -v
"$bundle/.venv/bin/python" -B scripts/demo_inner_loop.py
```

Launcher berbicara STDIO MCP dan menunggu client. Gunakan `get_verification_report`
dan `check_acceptance_criteria` dengan ID dari `run_verification`.
Konfigurasi JSON ada di [template proyek](marketplace/plugins/labariev-engineering/templates).
Template mencakup Python/Django, TypeScript/Next.js, Go, SQL, container,
Kubernetes, GitLab CI/CD dan ML. Periksa [batasan runner](docs/ARCHITECTURE.md)
sebelum menjalankan proyek yang membutuhkan layanan lokal atau build writable.

## Contoh prompt Codex

- “Gunakan $inner-loop di proyek contoh. Naikkan batas retry menjadi empat dan buktikan perilaku pada percobaan keempat.”
- “Gunakan $architecture-guard untuk aturan bahwa modul kebijakan retry tidak boleh mengimpor klien jaringan. Tunjukkan gate gagal pada fixture pelanggaran.”
- “Gunakan reviewer untuk meninjau diff akhir. Petakan temuan ke file, baris, skenario, dan kriteria yang terdampak.”
- “Gunakan $runtime-verify untuk menguji checkout pada instance lokal dengan data sintetis. Simpan screenshot bila membantu.”
