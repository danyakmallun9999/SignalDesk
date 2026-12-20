# SignalDesk

Workspace riset sinyal kripto dan simulasi **PAPER_ONLY** berbasis 20 aturan `@kocer_eth`.
Seluruh kode, data snapshot, log verifikasi, dan referensi riset disimpan rapi di folder ini.

> **Batas keamanan:** repositori ini tidak mengirim order *live*, tidak menyimpan API key/secret, dan tidak memiliki izin *withdraw*.

## Struktur Folder

```text
SignalDesk/
├── btc_paper_lab/             # Modul utama riset & paper trading BTC
│   ├── paper_config.json      # Parameter default & batas keras terkunci
│   ├── paper_lab.py           # Verifier kutipan, walk-forward, baseline, risk guard
│   ├── test_paper_lab.py      # Unit test modul & rem keras
│   ├── run_paper_default.py   # Masked check & inisialisasi entri hari #1
│   ├── check_btc_live.py      # Cek pasar publik (CoinGecko, F&G, RSS) + catat ledger
│   ├── dashboard_feed.py      # Feed lokal tanpa token untuk kartu Dashboard OpenBot
│   ├── data/                  # Snapshot data pasar & log skor berita terverifikasi
│   └── logs/                  # Buku ledger paper trading & log penolakan risk guard
├── docs/
│   └── ai-trading-research/   # Salinan acuan skill, 20 aturan & rumus, batas kode
├── scripts/
│   └── run_tests.ps1          # Skrip cepat unit test + cek feed dashboard
├── .gitignore
└── README.md
```

## Cara Menjalankan

Jalankan dari folder root repositori (`SignalDesk`):

```powershell
# 1. Jalankan unit test & sanity check dashboard feed
.\scripts\run_tests.ps1

# 2. Jalankan pengecekan BTC PAPER_ONLY (tarik data publik + cek berita RSS)
python btc_paper_lab\check_btc_live.py

# 3. Contoh cek output feed dashboard
python btc_paper_lab\dashboard_feed.py progress_text
```

## Jadwal Rutin OpenBot (WIB / UTC)

- **Daily Close (`07:05 WIB` / `00:05 UTC`)**: sampel harian independen utama (`counts_as_new_daily_sample: true`).
- **London Open (`15:00 WIB` / `08:00 UTC`)**: pemantauan katalis *intraday* Eropa (`false`).
- **US Open (`21:30 WIB` / `14:30 UTC`)**: pemantauan katalis *intraday* AS/makro/ETF (`false`).

Semua rutin membaca dan menulis langsung dari root repositori `SignalDesk` lokal.

## Label Data

- `measured`: diukur dari data pasar/sumber nyata (CoinGecko, alternative.me, RSS).
- `simulated`: hasil simulasi (contoh: Monte Carlo drawdown 5.000 run).
- `illustrative`: contoh rumus/parameter default sebelum data riil terkumpul.