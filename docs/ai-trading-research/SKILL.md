---
name: ai-trading-research
description: "Riset sinyal kripto/pasar berbasis AI secara terukur: skor teks/berita dengan bukti kutipan eksak, hitung break-even dan baseline, uji walk-forward pasca training cutoff, serta susun kode backtest dan paper trading dengan batas risiko tetap di luar model. Gunakan saat menilai berita/dokumen aset, merancang sinyal trading, mengaudit backtest, atau membangun simulasi paper trading."
example-prompt: "Skor 5 berita BTC hari ini pakai skala -2 sampai +2 dengan bukti kutipan, lalu hitung break-even hit rate untuk swing 1 harian dengan biaya round-trip 0,10%."
---

# AI Trading Research

Gunakan panduan ini untuk membangun, menguji, dan mengaudit alur riset trading berbasis AI secara jujur dan terukur. Prinsip inti diadaptasi dari panduan *How to Use AI to Win at Trading* (`@kocer_eth`, 20 aturan). Bukan nasihat keuangan.

## Pembagian peran tetap

Rantai trading terdiri dari empat mata rantai: `Data -> Signal -> Risk -> Order`.

- **AI (LLM) hanya di dua mata rantai awal**: membaca teks/dokumen (`Data`), mengubah teks menjadi skor numerik terverifikasi (`Signal`), dan menulis kode uji/backtest.
- **Kode tetap di luar model memegang dua mata rantai akhir**: perhitungan ukuran posisi berbasis volatilitas serta semua batas risiko (`Risk`), dan pengiriman order (`Order`).
- **Jangan pernah** menanyakan atau menjawab "beli apa besok?" sebagai opini bebas. Ubah setiap pertanyaan pasar menjadi tugas yang bisa diverifikasi: baca, urutkan, beri skor, atau uji apakah skor tersebut memprediksi sesuatu.

## Alur kerja lima langkah

1. **Tetapkan satu tugas baca sempit & kunci versi**
   - Satu skala tetap (`-2` sangat buruk, `-1` buruk, `0` tidak relevan/netral, `+1` baik, `+2` sangat baik), satu format keluaran, satu dokumen per panggilan.
   - Wajib keluarkan empat field untuk setiap dokumen:
     - `score`: integer `-2` sampai `+2` (gunakan teks saja; jika aset tidak disebut, kembalikan `0`)
     - `relevance`: `0.0` sampai `1.0` (seberapa langsung teks tentang aset tersebut)
     - `novelty`: `0.0` sampai `1.0` (seberapa baru informasi; berita kemarin bernilai mendekati `0`)
     - `quote`: satu kutipan persis dari teks sumber sebagai bukti
   - Hitung `signal = score * relevance * novelty`.
   - **Detektor kebohongan murah**: verifikasi `quote` di teks sumber dengan kode biasa (exact substring check setelah normalisasi spasi). Jika tidak ditemukan, buang skornya.
   - Simpan `prompt`, `model_version`, `timestamp`, sumber teks, dan seluruh field skor ke log. Jika satu kata prompt atau versi model berubah, perlakukan sebagai sinyal baru dan ulangi pengujian dari awal.

2. **Hitung break-even sebelum membangun apa pun**
   - Rumus: `EV = p * W - (1 - p) * L - c`, sehingga `break_even_p = (L + c) / (W + L)` dengan `W` = rata-rata untung, `L` = rata-rata rugi, `c` = total biaya round-trip (fee + spread + slippage).
   - Jika sinyal bahkan di atas kertas tidak melampaui `break_even_p`, hentikan di sana.
   - Default horizon kripto: **jam sampai harian** (aturan biaya: pergerakan harga tumbuh kira-kira `sqrt(waktu)`, sementara biaya tetap). Hindari 1 menit kecuali biaya terukur benar-benar menyisakan ruang.

3. **Uji jujur pasca training cutoff & walk-forward**
   - Data sebelum training cutoff model hanya untuk latihan, bukan bukti.
   - Uji kedua: samarkan nama aset, ticker, dan tanggal lalu jalankan ulang. Jika edge hilang saat nama disembunyikan, model hanya mengingat, bukan membaca sinyal.
   - Split **berdasarkan waktu** (*walk-forward*), **tidak pernah acak**. Sisipkan **gap** antara blok train dan test minimal sepanjang durasi tahan trade agar posisi yang dibuka di blok train tidak menutup di blok test.
   - Bandingkan terhadap minimal **tiga baseline**: (a) lempar koin, (b) buy and hold, (c) aturan paling sederhana dalam 10 baris kode (mis. hitung kata positif/negatif). Laporkan **selisih terhadap baseline terbaik**, bukan angka mentah.
   - Tambah fitur/input baru hanya jika bisa dijelaskan dalam **satu kalimat** mengapa masuk akal, dan nilai di data baru saja.

4. **Terapkan disiplin risiko & kode tetap**
   - Ukuran posisi ditentukan oleh rumus volatilitas, bukan paragraf AI yang terdengar yakin:
     `position = target_volatility / asset_volatility`
   - Jangan percaya persentase keyakinan lisan model ("90% yakin"). Kelompokkan prediksi lama berdasarkan label keyakinan lalu ukur hit rate aktual tiap kelompok.
   - Gunakan pengulangan panggilan (beberapa run) hanya untuk mendeteksi teks yang rancu/terbelah (untuk dilewati), bukan untuk menaikkan rasa percaya diri karena error satu model berkorelasi.
   - Putar batas keras dalam kode tetap di luar model: batas ukuran posisi maksimal, batas rugi harian, batas order per jam, daftar aset tetap, dan **tanpa izin withdraw**.

5. **Naiki empat tahap satu per satu**
   - `Backtest -> Pasca training cutoff -> Paper trading -> Uang kecil nyata`.
   - Agent riset dan paper trading **berhenti maksimal di tahap Paper trading**.
   - Tentukan syarat mati (*kill switch*: drawdown atau hit rate batas bawah) sejak hari pertama dan simulasikan rentetan rugi (*bad runs*) agar tidak panik mengubah prompt tiap minggu buruk.
   - Utamakan izin untuk **tidak melakukan apa-apa** (saring hanya sinyal terkuat) sebelum mengejar model yang lebih pintar.

## Referensi wajib

- Baca [references/20-rules-formulas.md](references/20-rules-formulas.md) untuk daftar lengkap 20 aturan, rumus, tabel break-even, IR, korelasi run, dan contoh ilustrasi.
- Baca [references/code-and-limits.md](references/code-and-limits.md) saat menulis skrip skoring, verifikator kutipan, backtest walk-forward, simulasi drawdown, atau pembungkus paper trading.

## Verifikasi sebelum melapor

- Apakah setiap skor berita/dokumen punya `quote` eksak yang benar-benar ada di teks sumber?
- Apakah angka biaya round-trip, `W`, `L`, dan `break_even_p` disebutkan eksplisit (atau ditandai sebagai asumsi/ilustrasi bila belum ada data riil)?
- Apakah semua hasil backtest memakai pemisahan waktu + gap, dibandingkan terhadap minimal 3 baseline, dan dipisahkan antara data latihan vs pasca training cutoff?
- Apakah tidak ada instruksi eksekusi order live, tidak ada rahasia/API key di chat atau log, dan tidak ada klaim kepastian profit?
