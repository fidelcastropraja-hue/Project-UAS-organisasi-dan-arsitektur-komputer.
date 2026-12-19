# Optimasi Cache Memory untuk Beban Kerja Campuran Menggunakan Skema 2-Way Set-Associative dengan Frequency-Aware LRU (FA-LRU)

Proyek Akhir Mata Kuliah **Organisasi dan Arsitektur Komputer**  
Program Studi Informatika, Fakultas Teknik, Universitas Bengkulu  
Tema: *"Transformative Computer Architecture: From Workloads to Efficient Systems"* (Target Kognitif: **C6-Creating**)

## Anggota Kelompok & Peran
1. **Dini Kayla Putri Rahmawati (G1A025030)** — *Architecture Designer* (Spesifikasi workload, diagram blok, alternatif desain, baseline)
2. **Nadhifa Arza Fakhirah (G1A025038)** — *Simulation Engineer* (Implementasi model usulan, integrasi modul, verifikasi fungsi)
3. **Fidel Castro Praja Pratama (G1A025102)** — *Performance Analyst* (Eksperimen, metrik kinerja, peer review, revisi model, dokumentasi)

---

## Struktur Repositori
```text
.
├── cache_sim.py                         # Simulator DirectMappedCache & TwoWaySetAssociativeCache (LRU & FA-LRU v1/v2)
├── workloads.py                         # Generator 4 workload terkontrol (Sequential, Random, Looping/Stride, Mixed)
├── test_functional.py                   # 7 skenario uji fungsional & edge cases dengan assert otomatis
├── run_experiments.py                   # Eksperimen utama, ablasi Mixed, & uji ketahanan 200-seed Random
├── README.md                            # Dokumentasi repositori, asumsi model, lisensi, dan transparansi AI
├── LICENSE                              # Lisensi MIT
└── docs/
    ├── 01_Proposal_Lampiran_A.md        # Proposal 1 halaman & Logbook 14 hari (Format Lampiran A)
    ├── 02_Laporan_Kelompok.md           # Laporan teknis lengkap (target 5–8 halaman)
    ├── 03_Logbook_Refleksi_Lampiran_B.md# Draf refleksi individu (200–300 kata) & peer assessment (Lampiran B)
    ├── 04_Kerangka_Presentasi.md        # Kerangka presentasi 8 slide + skrip pembagian bicara 15 menit
    ├── Presentasi_FA_LRU_8_Slide.html   # Dek presentasi 8 slide siap tayang/cetak PDF
    ├── diagram_blok_fa_lru.png          # Gambar diagram blok arsitektur (PNG)
    └── diagram_blok_fa_lru.svg          # Gambar diagram blok arsitektur (SVG)
```

---

## Cara Menjalankan Simulator & Pengujian
Simulator menggunakan **Python 3 standar** (teruji pada Python 3.12.10, tanpa pustaka eksternal).
```bash
python test_functional.py
python run_experiments.py
```

---

## Komponen Arsitektur & Asumsi Model
| Parameter | Direct-Mapped (Baseline) | 2-Way LRU (Ablasi) | 2-Way FA-LRU v2 (Usulan) |
| :--- | :--- | :--- | :--- |
| Kapasitas Total | 16 blok (64 word) | 8 set × 2 way = 16 blok (64 word) | 8 set × 2 way = 16 blok (64 word) |
| Ukuran Blok | 4 word (2 bit *offset*) | 4 word (2 bit *offset*) | 4 word (2 bit *offset*) |
| Pemetaan Indeks | 4 bit (`block_addr % 16`) | 3 bit (`block_addr % 8`) | 3 bit (`block_addr % 8`) |
| Kebijakan Replacement | Langsung timpa | LRU murni | Adaptasi LRFU + LFU-Aging (`freq_weight=1.5`, `max_freq=7`, aging `freq //= 2` tiap 32 akses) |
| Jumlah Tag Comparator | **1** komparator | **2** komparator paralel | **2** komparator paralel |
| Metadata Line + Set (ruang alamat 16-bit word) | 16 × (10 tag + 1 valid) = **176 bit** | 16 × (11 tag + 1 valid) + 8 × 1 LRU = **200 bit** | 16 × (11 tag + 1 valid + 3 freq) + 8 × 1 LRU = **248 bit** (+40,9% vs DM; atau **253 bit** jika menyertakan counter aging global 5-bit) |
| Asumsi *Hit Time* / *Miss Penalty* | **1,00** / **20,00** *model cycles* | **1,15** / **20,00** *model cycles* | **1,15** / **20,00** *model cycles* |

Catatan teknis kebijakan: karena `recency_rank` bernilai `{0, 1}` dan `freq_weight = 1.5 > 1.0`, keputusan *eviction* FA-LRU saat nilai frekuensi berbeda bekerja setara **Aging-LFU dengan *tie-break* LRU** (resensi menentukan korban apabila frekuensi sama). Pendekatan ini merupakan adaptasi dari konsep **LRFU** (penggabungan *recency* & *frequency*) dan **LFU-Aging** (*halving* periodik) untuk cache *2-way* berukuran kecil.

---

## Batas Simulasi (*Simulation Boundaries*)
1. **Satuan Waktu Abstrak:** AMAT dihitung dalam *model cycles*, bukan waktu eksekusi fisik (detik/ms) pada perangkat keras nyata.
2. **Operasi Baca (*Read-Only Trace*):** Simulator memodelkan akses baca (*word-addressed*) untuk mengisolasi pemetaan blok dan kebijakan *replacement*; kebijakan *write* dan koherensi multi-core berada di luar cakupan.
3. **Level Tunggal (16 Blok):** Kapasitas kecil dipilih agar jejak *cold*, *conflict/capacity miss*, *pollution*, dan *aging* dapat diaudit secara deterministik.

---

## Catatan Transparansi Penggunaan AI Generatif & Lisensi
- **Alat AI yang Digunakan:** **Antigravity** (Google DeepMind coding assistant).
- **Bagian yang Dibantu Antigravity:** Penyusunan struktur awal kode Python (`cache_sim.py`, `workloads.py`, `test_functional.py`, `run_experiments.py`), formulasi *type hints* dan *unit test*, penyusunan skrip uji ablasi dan *200-seed*, serta penyuntingan struktur dokumen Markdown (`docs/`).
- **Bagian yang Dikerjakan & Diverifikasi Kelompok:** Penetapan subsistem dan parameter desain *iso-capacity* 16 blok, peninjauan ulang klaim teknis (termasuk verifikasi ekuivalensi LFU tie-break LRU, ablasi *aging* vs saturasi, serta perbaikan perhitungan bit metadata 248 bit), eksekusi seluruh pengujian di terminal lokal, dan penguasaan materi untuk demo serta tanya jawab individu. *(Catatan: pengisian peer review nyata dari 2 pengulas luar, penulisan refleksi akhir dari pengalaman masing-masing anggota, dan pengisian skor penilaian sejawat tetap dikerjakan langsung oleh kelompok sebelum pengumpulan.)*
- **Lisensi:** Proyek ini dirilis di bawah **MIT License** — lihat berkas [LICENSE](LICENSE).
