# 20 Aturan & Rumus — How to Use AI to Win at Trading (`@kocer_eth`)

> Catatan: Seluruh contoh angka, tabel simulasi, dan persentase di dokumen ini berasal dari ilustrasi panduan `@kocer_eth` untuk edukasi dan kalibrasi kerangka berpikir, **bukan data pasar live**.

## 01 — Beri Model Satu Pekerjaan (`Data -> Signal -> Risk -> Order`)
- AI kuat di `Data` (membaca) dan `Signal` (memberi skor), **berbahaya** di `Risk` dan `Order`.
- Kesesuaian tugas:
  - Urutkan 500 headline: kuat, dapat diverifikasi.
  - Bandingkan dua filing/dokumen: kuat, dapat diverifikasi.
  - Tulis kode pengujian: bagus, dapat diverifikasi.
  - Tebak candle berikutnya: lemah, terlambat.
- **Aturan**: Jangan pernah tanya model mau beli apa. Minta ia membaca, mengurutkan, atau memberi skor, lalu uji apakah skornya memprediksi sesuatu.

## 02 — Pilih Alat yang Tepat
- Aturan polos (*plain rules*): input terbaik = satu ide jelas; risiko = terlalu sederhana.
- *Boosted trees*: input terbaik = tabel angka; risiko = overfitting.
- *Neural networks*: input terbaik = data sangat besar; risiko = sulit dijelaskan.
- *Language models* (LLM): input terbaik = teks; risiko = mengarang fakta.
- Kombinasi sehat: LLM mengubah teks menjadi angka; aturan polos atau model kecil menggabungkannya dengan harga, volume, dan volatilitas.
- **Aturan**: Teks masuk ke model bahasa, tabel angka masuk ke model kecil. Mulai dari alat paling sederhana yang bisa bekerja.

## 03 — Ubah Teks Menjadi Angka
- Skala tetap: `-2` (jelas buruk), `-1`, `0` (tanpa berita), `+1`, `+2` (jelas baik).
- Rumus sinyal: `signal = score * relevance * novelty` (`relevance` 0–1, `novelty` 0–1).
- Template prompt baku:
  `Score this text for {asset} from -2 to +2. Use only the text. If the asset is not mentioned, return 0. Return four fields: score, relevance, novelty, and one exact quote as proof.`
- Verifikasi kutipan dengan kode polos; bila tidak ada di sumber, buang skornya.
- Catat `prompt`, `model_version`, dan `timestamp` setiap skor.
- **Aturan**: Gunakan satu skala, satu prompt, dan satu versi model. Ubah salah satunya berarti pengujian dimulai dari nol.

## 04 — Cari Titik Break-Even
- `EV = p * W - (1 - p) * L - c`
- `break_even_p = (L + c) / (W + L)`
- Contoh ilustrasi biaya round-trip `0,10%`:
  - Win/Loss `2% / 1%` -> break-even `36,7%`
  - Win/Loss `1% / 1%` -> break-even `55,0%` (bukan 50%!)
  - Win/Loss `1% / 2%` -> break-even `70,0%`
- Contoh biaya (Win `1%`, Loss `1%`): `0,02%` -> `51%`, `0,05%` -> `52,5%`, `0,10%` -> `55%`, `0,20%` -> `60%`.
- **Aturan**: Hitung hit rate break-even sebelum membangun apa pun. Jika model tidak bisa mengalahkannya di atas kertas, berhenti di sana.

## 05 — Model Sudah Membaca Masa Depan
- Menguji LLM pada berita sebelum *training cutoff* rentan kebocoran memori (bukan prediksi).
- Dua pertahanan: (1) uji hanya data **setelah** training cutoff, (2) sembunyikan nama, ticker, dan tanggal lalu ulangi; jika edge hilang, itu hanya memori.
- **Aturan**: Hanya hasil setelah training cutoff yang dihitung. Anggap semua yang lebih lama hanya latihan.

## 06 — Sepuluh Jawaban Bukan Sepuluh Opini
- Rumus ukuran sampel efektif jika error berkorelasi `rho`:
  `n_eff = n / (1 + (n - 1) * rho)`
- Contoh 10 run: `rho = 0` -> `10,0`; `rho = 0,3` -> `2,7`; `rho = 0,7` -> `1,4`.
- Lima agen AI yang berdebat di atas satu model yang sama mengalami masalah korelasi yang sama.
- **Aturan**: Gunakan pengulangan run untuk mendeteksi kasus rancu (untuk dilewati), bukan untuk merasa lebih yakin. Untuk opini kedua yang nyata, gunakan data berbeda.

## 07 — Jangan Percaya Keyakinan Lisan Model
- Label seperti "90% yakin" hanyalah frasa teks, bukan frekuensi terkalibrasi.
- Kelompokkan prediksi masa lalu berdasarkan confidence yang diucapkan, lalu hitung hit rate aktual masing-masing kelompok.
- **Aturan**: Tentukan ukuran dari hit rate terukur tiap kelompok. Keyakinan yang diucapkan hanya label.

## 08 — Pisahkan Berdasarkan Waktu, Jangan Pernah Acak
- Pengacakan baris membocorkan masa depan ke masa lalu.
- Gunakan *walk-forward testing*: latih di masa lalu -> beri **gap** minimal sepanjang durasi tahan trade -> uji di blok masa depan -> geser maju.
- **Aturan**: Latih di masa lalu, sisakan gap, uji di masa depan. Jika satu baris teracak masuk, buang hasilnya.

## 09 — Makin Banyak Input, Makin Banyak Ilusi
- Simulasi noise murni (252 hari, 1.500 run) dengan 50 input acak bisa mencapai Sharpe in-sample `6,5`, tetapi `~0` pada data baru.
- **Aturan**: Tambahkan input hanya jika bisa dijelaskan dalam satu kalimat mengapa input itu seharusnya bekerja. Nilai hanya pada data baru.

## 10 — Kalahkan Baseline Bodoh
- Minimal tiga baseline pada hari yang sama: (1) lempar koin (`50%`), (2) *buy and hold*, (3) aturan paling sederhana dalam 10 baris kode (mis. hitung kata positif vs negatif).
- **Aturan**: Laporkan selisih terhadap baseline terbaik, jangan pernah angka mentah. Jika selisihnya nol, pakai baseline saja.

## 11 — Edge Kecil, Banyak Taruhan Independen
- `IR ≈ IC * sqrt(N)` (`IC` = korelasi skor dengan hasil berikutnya, nilai `0,05` sudah bagus; `N` = jumlah taruhan **independen** per tahun).
- Contoh sebelum biaya: `IC 0,05` & `N=100` -> `IR 0,50`; `IC 0,05` & `N=1.000` -> `IR 1,58`; `IC 0,02` & `N=2.500` -> `IR 1,00`.
- Catatan kripto: 50 koin yang bergerak bersama lebih dekat ke 1 taruhan daripada 50 taruhan.
- **Aturan**: Jangan mencari satu panggilan sempurna. Cari edge kecil yang berulang di taruhan yang benar-benar berbeda.

## 12 — Kecepatan Itu Mahal
- Pergerakan harga tumbuh sebanding `sqrt(waktu)`, tetapi biaya tetap sama.
- Contoh ilustrasi (volatilitas tahunan `50%`, biaya `0,10%`):
  - `1 menit`: gerak khas `0,07%`, porsi biaya `145%`, hit rate perlu: mustahil
  - `15 menit`: gerak khas `0,27%`, porsi biaya `37%`, hit rate perlu `68,7%`
  - `1 jam`: gerak khas `0,53%`, porsi biaya `19%`, hit rate perlu `59,4%`
  - `1 hari`: gerak khas `2,62%`, porsi biaya `4%`, hit rate perlu `51,9%`
- **Aturan**: Mulai dari waktu tahan jam atau hari. Pergi lebih cepat hanya bila biaya terukur menyisakan ruang.

## 13 — Ukur Posisi Berdasarkan Volatilitas
- `position = target_volatility / asset_volatility`
- Contoh (target volatilitas `10%`): vol `10%` -> `100%`, vol `20%` -> `50%`, vol `50%` -> `20%`, vol `80%` -> `12,5%`.
- **Aturan**: Biarkan AI memilih arah dan rumus memilih ukuran. Jangan pernah biarkan paragraf yang terdengar percaya diri memperbesar posisi.

## 14 — Pasang Rem di Luar Model
- Prompt "hati-hati" bukan kontrol keamanan; agent bisa salah baca angka, mengulang order, atau terkena prompt injection dari halaman web.
- Contoh batas keras dalam kode tetap:
  - Ukuran posisi terbesar: `20%` akun
  - Batas rugi harian: `2%`
  - Order per jam: `10`
  - Aset yang diizinkan: daftar tetap
  - Hak withdraw: **tidak ada**
- **Aturan**: Batas hidup di kode yang tidak bisa diedit model. Kuncinya boleh berdagang (jika kelak diaktifkan manusia), tetapi tidak pernah bisa withdraw.

## 15 — Kesalahan Berlipat Ganda
- `P(all correct) = q^k`
- 10 langkah dengan akurasi `95%` per langkah hanya menghasilkan `60%` benar seluruhnya.
- **Aturan**: Pangkas setiap langkah yang bisa diganti kode polos. Periksa sisanya sebelum keluar.

## 16 — Setiap Edge Memudar
- Butuh sampel besar untuk membedakan nasib buruk dari matinya edge:
  `n ≈ (1.64 + 0.84)^2 * 0.25 / 0.05^2 ≈ 620 trade` (untuk mendeteksi turunnya hit rate dari `55%` ke `50%`).
- **Aturan**: Tentukan titik keluar (drawdown atau hit rate pemati sistem) sejak hari pertama. Jangan bernegosiasi nanti.

## 17 — Studi Kasus: News Agent
- Semua sinyal (`54%` hit rate, win/loss `1%`, biaya `0,10%`): sebelum biaya `+0,08%`, sesudah biaya `-0,02%` (rugi pelan-pelan).
- Hanya sinyal terkuat (`58%` hit rate): sebelum biaya `+0,16%`, sesudah biaya `+0,06%`.
- Uji signifikansi (`t = 2`, simpangan baku `~1%`): `(2 * 1 / 0.06)^2 ≈ 1.100 trade` (~1,5 tahun pada 2 trade/hari).
- **Aturan**: Peningkatan terbaik untuk kebanyakan bot bukanlah model yang lebih pintar, melainkan izin untuk **tidak melakukan apa-apa**.

## 18 — Bot Bagus pun Terlihat Rusak
- Simulasi 20.000 run × 500 trade (ilustrasi edge positif `58%`, win `+0,90%`, loss `-1,10%` pasca biaya):
  - Tidak beruntung (1 dari 20): `-8%`
  - Median: `+32%`
  - Beruntung (1 dari 20): `+89%`
  - Run yang rugi: `11%`
  - Median worst drawdown: `15%`
  - Worst drawdown (1 dari 20): `28%`
- **Aturan**: Simulasikan run terburuk sebelum live. Ubah sistem hanya bila ia keluar dari rentang itu, bukan karena terasa menyakitkan.

## 19 — Ringkasan Satu Halaman
Alur tertutup: `Text -> Score -> Test -> Limit -> Trade` (umpan balik: `log every result and rescore`).
1. Beri model satu tugas baca sempit dan skala tetap; simpan prompt dan versinya.
2. Uji hanya pasca training cutoff, maju dalam waktu dengan gap, dan dengan nama disembunyikan.
3. Kurangi biaya nyata; bandingkan hit rate terukur dengan break-even.
4. Ukur ukuran posisi dari volatilitas; simpan batas di kode yang tak bisa disentuh model.
5. Catat setiap skor dan hasil; matikan di batas yang ditulis sejak hari pertama.

## 20 — Empat Tahap Sebelum Ukuran Nyata
1. **Backtest**: murah dan mudah menipu; hanya untuk membunuh ide buruk, bukan membuktikan ide bagus.
2. **Pasca training cutoff**: ujian jujur pertama karena model tidak mungkin mengingat hasilnya.
3. **Paper trading**: menyingkap delay, gangguan, dan data rusak (belum menunjukkan fill asli).
4. **Uang kecil nyata**: fill asli, biaya asli, emosi asli.
- **Aturan**: Naik satu tahap setiap kali. Jika satu tahap gagal, turun kembali dan jangan melompatinya.
