# Standar Kode, Verifikasi & Batas Keras (Paper Trading & Backtest)

Gunakan daftar ini setiap kali menulis atau mengaudit skrip Python/JS untuk skoring, backtest, atau simulasi paper trading.

## 1. Bentuk data minimal (`score_log.jsonl` / CSV)

Setiap baris skor menyimpan kolom berikut tanpa pengecualian:
- `id`: unik (hash sumber + aset + versi prompt)
- `published_at_utc` dan `scored_at_utc`: ISO-8601 UTC
- `asset`: ticker dari daftar tetap (mis. `BTC`, `ETH`, `SOL`)
- `source_url` atau `source_id`
- `prompt_version` (hash/tag teks prompt baku)
- `model_version` (id model + parameter)
- `score` (`-2..+2`), `relevance` (`0..1`), `novelty` (`0..1`)
- `signal` (`score * relevance * novelty`, dihitung kode, bukan LLM)
- `quote`: string kutipan eksak dari sumber
- `quote_verified`: boolean hasil cek substring kode biasa (normalisasi whitespace)
- `masked_test`: boolean (apakah nama/ticker/tanggal sudah disamarkan)
- `split_bucket`: `practice_pre_cutoff` | `eval_post_cutoff` | `paper_live`

## 2. Modul wajib yang dipisah jelas

1. **Quote verifier (kode murni)**: tolak dan tandai `quote_verified = false` bila `quote` tidak ada di teks sumber. Skor tak terverifikasi tidak pernah masuk sinyal.
2. **Walk-forward splitter (kode murni)**:
   - Urutkan kronologis, dilarang `shuffle=True`.
   - Sisipkan gap `>= max_holding_period` antara akhir `train` dan awal `test`.
   - Tulis unit test sederhana yang memastikan `max(train_exit_time) < min(test_entry_time)`.
3. **Break-even & baseline evaluator**:
   - Hitung `EV = p*W - (1-p)*L - c` dan `break_even_p = (L + c) / (W + L)` setelah biaya round-trip nyata.
   - Selalu bandingkan hasil terhadap tiga baseline pada periode yang identik: koin (`p=0.5`), buy-and-hold, dan aturan polos 10 baris.
   - Hitung metrik korelasi antar aset untuk memperkirakan breadth independen `N` yang realistis (bukan sekadar jumlah koin).
4. **Volatility sizer (kode murni)**:
   - `raw_weight = target_vol / realized_asset_vol`
   - Klamp dengan `max_position_pct` (contoh default konservatif: `0.20`).
5. **Hard risk guard untuk simulasi paper trading (terpisah dari prompt)**:
   - Daftar aset yang diizinkan (`ALLOWED_ASSETS`).
   - `MAX_POSITION_PCT` (contoh `0.20`).
   - `DAILY_LOSS_STOP_PCT` (contoh `0.02`).
   - `MAX_ORDERS_PER_HOUR` (contoh `10`).
   - `MODE = "PAPER_ONLY"` — menolak setiap percobaan kirim order ke endpoint live.
   - Setiap penolakan dicatat ke log dengan alasan eksplisit.
6. **Monte Carlo drawdown simulator**:
   - Simulasikan minimal ribuan lintasan dari distribusi win/loss/hit-rate pasca biaya untuk melihat median drawdown dan worst 1-in-20 drawdown **sebelum** menguji paper trading.
   - Catat batas *kill switch* hari pertama (drawdown atau hit-rate minimum pada `n` trade).

## 3. Bar kualitas kode (ramping & terverifikasi)

- Nama struktur data dulu sebelum logika. Kode paling sederhana yang bekerja (bias ke fungsi murni tanpa lapisan wrapper berlebihan).
- Validasi ketat di batas input (data harga hilang, timestamp duplikat/mundur, JSON LLM cacat, kutipan palsu).
- Angka yang dilaporkan wajib disertai perintah/skrip reproduksinya dan label jelas: `measured` (diukur dari data nyata), `simulated` (simulasi), atau `illustrative` (contoh rumus).
- Jangan pernah menaruh API key, token exchange, atau izin withdraw di kode, tabel bersama, atau chat.
