# Validasi LabAriev

Validasi dilakukan di Ubuntu 26.04 LTS, kernel WSL2 6.18.33.2, Codex CLI
0.172.0, Python 3.14.4, Node.js 26.13.1, npm 11.20.0, serta uv dan uvx
0.13.10. Lockfile memasang MCP Python SDK 1.30.0.

## Hasil pengujian

| Perintah atau pemeriksaan | Hasil |
| --- | --- |
| `codex --version`, `codex mcp list`, `codex plugin --help`, dan `codex app-server generate-json-schema` | CLI dan skema tersedia. Lima MCP lama terdaftar. |
| `uv lock` dan `uv sync --locked --project marketplace/plugins/labariev-engineering` | Dependensi diselesaikan dan dipasang. Akses PyPI memerlukan izin jaringan sesi. |
| `quick_validate.py <folder-skill>` | Sebelas skill valid menurut validator skill-creator. |
| `LABARIEV_TEST_BWRAP=1 <venv>/bin/python -B -m unittest discover -s tests -v` | 10 tes lulus dalam 9,658 detik. SDK STDIO menemukan 10 tool. Codex app-server menemukan skill inner-loop dan 10 tool di kedua mode. |
| `<venv>/bin/python -B scripts/demo_inner_loop.py` | Baseline gagal pada kriteria percobaan 3. Hasil akhir lulus pada keenam input CLI. |
| `bash -n` untuk tiga launcher dan `git diff --check` | Lulus. |

Tes Bubblewrap memeriksa akses tulis ke workspace, akses soket, pewarisan
descriptor dan environment, timeout, output berlebih, exit 7, dan status Git.
Tes installer memakai Codex asli pada direktori sementara, termasuk instalasi
ulang, preservasi aset yang berubah, serta simulasi pemulihan config dan cache
plugin setelah kegagalan. Konfigurasi pengguna diperiksa melalui dry-run.

Empat MCP lama merespons panggilan uji dari sesi ini. Serena aktif serta
Context7, Sequential Thinking, dan OpenAI Developer Docs mengembalikan
hasil. Playwright MCP merespons dengan kesalahan karena Chrome belum ada di
`/opt/google/chrome/chrome`. Cache paket lokal melaporkan Playwright MCP
0.0.86, Sequential Thinking 2.2.0, dan Serena 2.1.1.dev0. Versi deployment
server HTTP tidak diverifikasi.

## Sampel inner loop

Perubahan pada salinan sementara menaikkan batas dari tiga ke empat.
Feature map dan kriteria mengikuti entry point CLI. Review independen
mengonfirmasi perilaku 3→retry dan 4→stop dan meminta deskripsi kriteria
mencakup kedua sisi batas. Deskripsi diperbaiki sebelum rerun.

| Bukti | Hasil |
| --- | --- |
| Baseline MCP `abd02caff31e4dd9aed233af39311acb`, 11:09:06 UTC | Architecture dan statechart lulus. |
| Baseline runtime, `python -B app.py 3` | Exit 0 dan stdout `stop`. Kriteria mengharapkan `retry`, sehingga hasil runtime Failed. |
| MCP setelah perubahan `8fdcffdc4fa8419b986cbbb0edb022eb`, 11:09:07 UTC | Architecture dan statechart lulus. |
| Runtime setelah perubahan, `python -B app.py N` | `-1, 4, 20` menghasilkan `stop`. `0, 2, 3` menghasilkan `retry`. Semua exit 0. |

Kriteria CLI tetap Not executed di laporan otomatis MCP karena kriteria
tersebut memakai bukti runtime terpisah. Demo mencatat bukti runtime tersebut
sebagai Passed. Browser dan inferensi model Codex di luar cakupan demo CLI.
