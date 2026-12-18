# Prediksi Kebutuhan Perlengkapan (Skripsi)

## Menjalankan aplikasi web
```
cd C:\skripsi-prediksi-logistik
pip install -r requirements.txt
streamlit run app/app.py
```
Browser terbuka di http://localhost:8501. Menu: Rekomendasi Pengajuan (User), Tinjauan Pengajuan (Admin), Evaluasi Model.

## Menjalankan API (untuk disambungkan ke backend/frontend)
```
uvicorn api.main:app --port 8000
```
Dokumentasi interaktif (Swagger): http://localhost:8000/docs

| Method | Path | Fungsi |
|---|---|---|
| GET | `/health` | cek server |
| GET | `/unit`, `/barang` | daftar unit dan barang katalog (ID untuk request) |
| GET | `/riwayat?unit_id=&barang_key=` | riwayat pengajuan unit-barang |
| POST | `/prediksi/rekomendasi` | rekomendasi jumlah pengajuan (user) |
| POST | `/prediksi/tinjauan` | perkiraan ACC dan kemungkinan dipangkas (admin) |
| GET | `/model/info` | algoritma, metrik, keterbatasan |

Contoh:
```
curl -X POST localhost:8000/prediksi/tinjauan -H "Content-Type: application/json" \
  -d '{"unit_id":39,"barang_key":"k17","semester":"ganjil","tipe_pengajuan":"tahunan","ujian":"Default","bulan":9,"jumlah_diajukan":50}'
```
CORS saat ini terbuka untuk semua origin (`api/main.py`); batasi ke domain frontend saat dipakai sungguhan.

## Alur data (jalankan berurutan bila data berubah)
1. `notebooks/01_data_extraction_cleaning.ipynb` - baca dump SQL, bersihkan
2. `notebooks/02_eda_feature_engineering.ipynb` - EDA dan fitur (hanya katalog)
   - `notebooks/02b_fitur_dengan_lainnya.ipynb` - varian yang menyertakan "lainnya", khusus untuk klasifikasi
3. `notebooks/03_modeling_evaluation.ipynb` - regresi: Model 1 (jumlah pengajuan), Model 2 (jumlah ACC)
4. `notebooks/04_klasifikasi_pemangkasan.ipynb` - klasifikasi pengajuan dipangkas
5. `notebooks/05_tuning_klasifikasi.ipynb` - tuning (memakai dataset dari 02b)

Model yang dipakai aplikasi ada di `models/`.

Data mentah (`data/raw/unikom_perlengkapan.sql`) tidak disertakan di repositori karena memuat data pribadi pegawai. Untuk menjalankan notebook 01, letakkan dump SQL di `data/raw/unikom_perlengkapan.sql`. Dataset olahan di `data/processed` sudah cukup untuk menjalankan notebook 02b sampai 05, aplikasi web, dan API.
