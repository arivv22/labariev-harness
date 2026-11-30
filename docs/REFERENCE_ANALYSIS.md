# Analisis referensi

Lauren Tan menempatkan pemeriksaan deterministik, pembatasan arsitektur, dan verifikasi runtime di dalam iterasi coding. Feature map menghubungkan cara pengguna mengakses fitur dengan hasil yang dapat diamati. Property testing dan verifikasi formal melengkapi pengujian contoh pada area yang berisiko. Teks pendamping menghubungkan slide dengan transkrip bertimestamp. Halaman YouTube mengonfirmasi judul. Permintaan langsung ke unggahan X mendapat HTTP 403. [Presentasi](https://www.youtube.com/watch?v=O_zcc6Xl12g) · [Slide dan transkrip](https://shared.btbytes.com/2026/all-code-is-slop-except-mine.html) · [Unggahan X](https://x.com/poteto/status/2121673563489140863)

## Upstream yang diperiksa

Clone `cursor/plugins` diperiksa pada commit `837719080ab799afe01f1ed142f0feb64a6302bf`. Paket pstack melaporkan versi 0.15.49. Manifest root memakai Agent Plugins 1.0. Manifest Cursor menambahkan metadata dan lokasi agen Markdown. Workflow GitHub memvalidasi skema dengan Node 22 dan Ajv, memeriksa hasil generator tree harness, serta menguji skrip skill dengan Node test dan fast-check. [Paket pstack](https://github.com/cursor/plugins/tree/837719080ab799afe01f1ed142f0feb64a6302bf/pstack) · [Workflow](https://github.com/cursor/plugins/blob/837719080ab799afe01f1ed142f0feb64a6302bf/.github/workflows/validate-plugins.yml)

| Upstream | Keputusan LabAriev |
| --- | --- |
| `sharpen`, `in-your-own-words` | Alur singkat yang berpotensi dipakai langsung. Adaptasi memakai pemicu dan bukti yang sesuai dengan Codex. |
| `create-verification-skill`, `maintain-verification-skill`, `principle-prove-it-works` | Feature map dan runtime verification mengikuti entry point serta hasil yang diamati. |
| `statechart`, `create-formal-verification-skill` | Tulis ulang pemeriksa graph JSON. TLC dan Lean opsional lewat skill formal untuk pekerjaan yang membutuhkannya. |
| `principle-boundary-discipline`, `principle-encode-lessons-in-structure` | Aturan impor Python yang bisa gagal secara deterministik. |
| `poteto-mode`, playbook feature dan bug fix | Inner loop dengan baseline, review independen, dan batas iterasi. |
| Benny, PR babysitting, autopilot, script bootstrap | Di luar lingkup inner loop. |

Paket upstream memakai MIT, hak cipta 2026 Lauren Tan. Skill di sini ditulis untuk LabAriev dan memuat atribusi pada konsep yang diadaptasi. Salinan lisensi upstream ada di dokumentasi paket. [Lisensi pstack](https://github.com/cursor/plugins/blob/837719080ab799afe01f1ed142f0feb64a6302bf/pstack/LICENSE)

## Kompatibilitas Codex

- Agen standalone memakai `name`, `description`, dan `developer_instructions` di `$CODEX_HOME/agents`. Model, izin, dan MCP mengikuti sesi induk. [Dokumentasi subagen](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- Skill standalone dipasang ke `~/.agents/skills`. Plugin memakai manifest kompatibilitas `.codex-plugin/plugin.json`, dengan `skills` dan `mcpServers` yang menunjuk berkas lokal. CLI 0.172.0 mengonfirmasi pemasangan dan penghapusan marketplace lokal. Agen tetap dipasang tersendiri. [Dokumentasi plugin](https://developers.openai.com/plugins) · [Pengemasan](https://developers.openai.com/plugins/build/plugins)
- SDK Python resmi v1.30.0 menggunakan FastMCP STDIO. Context7 dipakai untuk dokumentasi SDK dan Codex. OpenAI Developer Docs MCP dipakai untuk manifest dan peran. [SDK Python MCP](https://github.com/modelcontextprotocol/python-sdk)

## Keputusan asli dan batasan

Pemilihan workspace dari operator, digest persetujuan argv, pembatasan proses Linux, format JSON untuk kriteria, dan penyimpanan laporan terbatas merupakan desain LabAriev. Checker statechart mendukung graph datar dan deterministik. Checker impor mendeteksi impor absolut statis pada file Python yang didaftarkan. Audit dinamis, cakupan seluruh modul, dan pembuktian model memerlukan pemeriksa yang sesuai.
