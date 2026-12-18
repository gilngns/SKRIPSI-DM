"""Logika prediksi untuk aplikasi web: membangun fitur satu pengajuan lalu memanggil model yang sudah disimpan.

Fitur riwayat dihitung dari dataset_siap_latih.csv (seluruh baris berlabel dianggap 'periode sebelumnya'),
dengan aturan yang sama seperti notebook 02.
"""
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC, MODELS = ROOT / "data" / "processed", ROOT / "models"
ONEHOT_SRC = ["kategori", "semester", "tipe_pengajuan", "tipe_barang", "ujian"]


class Prediktor:
    def __init__(self):
        self.ds = pd.read_csv(PROC / "dataset_siap_latih.csv", parse_dates=["date", "aktif_mulai"])
        self.map = json.loads((PROC / "encoder_mapping.json").read_text(encoding="utf-8"))
        self.ds_k = pd.read_csv(PROC / "dataset_siap_latih_semua.csv", parse_dates=["date", "aktif_mulai"])
        self.map_k = json.loads((PROC / "encoder_mapping_semua.json").read_text(encoding="utf-8"))
        self.m_user = joblib.load(MODELS / "model_user_rekomendasi_pengajuan.joblib")
        self.m_admin = joblib.load(MODELS / "model_admin_rekomendasi_acc.joblib")
        self.m_klas = joblib.load(MODELS / "klasifikasi_admin_dipangkas.joblib")
        pre = tuple(f"{s}_" for s in ONEHOT_SRC)
        self.onehot_cols = [c for c in self.ds.columns if c.startswith(pre)]
        self.onehot_cols_k = [c for c in self.ds_k.columns if c.startswith(pre)]
        self.glob = {}
        for nama, d in [("reg", self.ds), ("klas", self.ds_k)]:
            self.glob[nama] = (d["jumlah_diajukan"].mean(), d["jumlah_disetujui"].mean(),
                               1 - d["jumlah_disetujui"].sum() / d["jumlah_diajukan"].sum())

    def daftar_unit(self):
        return (self.ds[["unit_id", "unit_nama"]].drop_duplicates("unit_id").sort_values("unit_nama").reset_index(drop=True))

    def daftar_barang(self):
        d = self.ds.sort_values("periode_urut")
        return (d.groupby("barang_key_nama").tail(1)[["barang_key_nama", "nama_barang", "kategori", "tipe_barang", "harga"]]
                .sort_values("nama_barang").reset_index(drop=True))

    def riwayat(self, unit_id, barang_key):
        d = self.ds
        r = d[(d["unit_id"] == unit_id) & (d["barang_key_nama"] == barang_key)]
        return r[["date", "periode_urut", "tipe_pengajuan", "semester", "ujian", "jumlah_diajukan", "jumlah_disetujui"]].sort_values("date")

    @staticmethod
    def _pangkas(sub, glob_p):
        s = sub["jumlah_diajukan"].sum()
        return 1 - sub["jumlah_disetujui"].sum() / s if s > 0 else glob_p

    def fitur(self, unit_id, barang_key, semester, tipe_pengajuan, ujian, bulan, jumlah_diajukan=None, klasifikasi=False):
        """klasifikasi=True memakai dataset & encoder yang menyertakan item 'lainnya' (untuk model klasifikasi)."""
        d, mp = (self.ds_k, self.map_k) if klasifikasi else (self.ds, self.map)
        onehot_cols = self.onehot_cols_k if klasifikasi else self.onehot_cols
        glob_d, glob_a, glob_p = self.glob["klas" if klasifikasi else "reg"]
        brg = d[d["barang_key_nama"] == barang_key].sort_values("periode_urut").iloc[-1]
        unit_rows = d[d["unit_id"] == unit_id].sort_values("periode_urut")
        jabatan_id = int(unit_rows.iloc[-1]["jabatan_id"]) if len(unit_rows) else int(d["jabatan_id"].mode()[0])
        ub = d[(d["unit_id"] == unit_id) & (d["barang_key_nama"] == barang_key)]
        b = d[d["barang_key_nama"] == barang_key]

        r = {}
        r["hist_avg_diajukan_ub"] = ub["jumlah_diajukan"].mean() if len(ub) else np.nan
        r["hist_n_ub"] = float(len(ub))
        r["hist_avg_acc_ub"] = ub["jumlah_disetujui"].mean() if len(ub) else np.nan
        r["hist_avg_diajukan_b"] = b["jumlah_diajukan"].mean() if len(b) else np.nan
        r["hist_avg_acc_b"] = b["jumlah_disetujui"].mean() if len(b) else np.nan
        r["hist_avg_diajukan"] = pd.Series([r["hist_avg_diajukan_ub"], r["hist_avg_diajukan_b"], glob_d]).dropna().iloc[0]
        r["hist_avg_acc"] = pd.Series([r["hist_avg_acc_ub"], r["hist_avg_acc_b"], glob_a]).dropna().iloc[0]
        r["hist_pangkas_tipe"] = self._pangkas(d[d["tipe_barang"] == brg["tipe_barang"]], glob_p)
        r["hist_pangkas_kategori"] = self._pangkas(d[d["kategori"] == brg["kategori"]], glob_p)
        r["hist_pangkas_unit"] = self._pangkas(d[d["unit_id"] == unit_id], glob_p)
        r["punya_hist_ub"] = int(len(ub) > 0)
        r["punya_hist_b"] = int(len(b) > 0)
        r["punya_hist_acc"] = int(r["hist_avg_acc_ub"] == r["hist_avg_acc_ub"] or r["hist_avg_acc_b"] == r["hist_avg_acc_b"])
        for c in ["hist_avg_diajukan_ub", "hist_avg_acc_ub", "hist_avg_diajukan_b", "hist_avg_acc_b"]:
            if r[c] != r[c]: r[c] = 0.0

        r["harga"], r["harga_imputed"], r["bulan"] = float(brg["harga"]), int(brg["harga_imputed"]), int(bulan)
        r["unit_id_enc"] = mp["unit_id"].get(str(unit_id), -1)
        r["jabatan_id_enc"] = mp["jabatan_id"].get(str(jabatan_id), -1)
        r["id_barang_enc"] = mp["barang_key_nama"].get(barang_key, -1)
        for c in onehot_cols: r[c] = 0
        for src, val in [("kategori", brg["kategori"]), ("semester", semester), ("tipe_pengajuan", tipe_pengajuan),
                         ("tipe_barang", brg["tipe_barang"]), ("ujian", ujian)]:
            if f"{src}_{val}" in r: r[f"{src}_{val}"] = 1
        j = jumlah_diajukan if jumlah_diajukan is not None else 0
        r["jumlah_diajukan"] = j
        r["estimasi_biaya"] = j * r["harga"]
        r["rasio_diajukan_hist"] = j / r["hist_avg_diajukan"] if r["hist_avg_diajukan"] > 0 else 1.0
        return pd.DataFrame([r]), brg

    def rekomendasi_user(self, unit_id, barang_key, semester, tipe_pengajuan, ujian, bulan):
        X, brg = self.fitur(unit_id, barang_key, semester, tipe_pengajuan, ujian, bulan)
        b = self.m_user
        ylog = float(b["model"].predict(X[b["features"]])[0])
        jumlah = float(np.expm1(max(ylog, 0)))
        return {"jumlah": jumlah, "baseline": float(X["hist_avg_diajukan"].iloc[0]),
                "punya_hist_ub": int(X["punya_hist_ub"].iloc[0]), "punya_hist_b": int(X["punya_hist_b"].iloc[0]),
                "n_ub": int(X["hist_n_ub"].iloc[0]), "harga": float(X["harga"].iloc[0]), "barang": brg}

    def tinjauan_admin(self, unit_id, barang_key, semester, tipe_pengajuan, ujian, bulan, jumlah_diajukan):
        X, brg = self.fitur(unit_id, barang_key, semester, tipe_pengajuan, ujian, bulan, jumlah_diajukan)
        Xk, _ = self.fitur(unit_id, barang_key, semester, tipe_pengajuan, ujian, bulan, jumlah_diajukan, klasifikasi=True)
        ba, bk = self.m_admin, self.m_klas
        rasio = float(np.clip(ba["model"].predict(X[ba["features"]])[0], 0, 1))
        prob = float(bk["model"].predict_proba(Xk[bk["features"]])[0, 1])
        return {"acc": rasio * jumlah_diajukan, "rasio": rasio, "prob_dipangkas": prob, "ambang": bk.get("ambang", 0.5),
                "estimasi_biaya": jumlah_diajukan * float(X["harga"].iloc[0]), "harga": float(X["harga"].iloc[0]),
                "hist_avg": float(X["hist_avg_diajukan"].iloc[0]), "punya_hist_ub": int(X["punya_hist_ub"].iloc[0]),
                "barang": brg}
