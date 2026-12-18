"""REST API prediksi kebutuhan perlengkapan.

Jalankan:  uvicorn api.main:app --reload --port 8000     (dari folder project)
Dokumentasi interaktif: http://localhost:8000/docs
"""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
import sys

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from prediksi import Prediktor  # noqa: E402

VERSI = "1.0.0"
state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["p"] = Prediktor()
    yield
    state.clear()


app = FastAPI(title="API Prediksi Kebutuhan Perlengkapan", version=VERSI, lifespan=lifespan,
              description="Rekomendasi jumlah pengajuan (user) dan tinjauan pengajuan (admin). "
                          "Hasil berupa saran pendukung keputusan, bukan keputusan akhir.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def P() -> Prediktor:
    return state["p"]


class Konteks(BaseModel):
    unit_id: int = Field(..., description="ID unit (lihat GET /unit)")
    barang_key: str = Field(..., description="Kunci barang katalog, mis. 'k17' (lihat GET /barang)")
    semester: Literal["ganjil", "genap", "tahunan"] = "tahunan"
    tipe_pengajuan: Literal["tahunan", "kelas", "ujian"] = "tahunan"
    ujian: Literal["Default", "uts", "uas"] = "Default"
    bulan: int = Field(9, ge=1, le=12, description="Bulan pengajuan (1-12)")


class TinjauanReq(Konteks):
    jumlah_diajukan: int = Field(..., ge=1, description="Jumlah yang diajukan")


class RekomendasiRes(BaseModel):
    unit_id: int
    barang_key: str
    nama_barang: str
    jumlah_disarankan: int
    rata_rata_riwayat: float
    harga_satuan: float
    perkiraan_biaya: float
    punya_riwayat_unit_barang: bool
    jumlah_pengajuan_sebelumnya: int
    sumber_riwayat: Literal["unit_barang", "barang", "tidak_ada"]
    catatan: str


class TinjauanRes(BaseModel):
    unit_id: int
    barang_key: str
    nama_barang: str
    jumlah_diajukan: int
    jumlah_disetujui_diperkirakan: int
    rasio_disetujui: float
    kemungkinan_dipangkas: float
    ditandai_dipangkas: bool
    ambang: float
    estimasi_biaya_diajukan: float
    rata_rata_riwayat: float
    catatan: str


def _cek(unit_id: int, barang_key: str):
    p = P()
    if unit_id not in set(p.daftar_unit()["unit_id"]):
        raise HTTPException(404, f"unit_id {unit_id} tidak ditemukan. Lihat GET /unit.")
    if barang_key not in set(p.daftar_barang()["barang_key_nama"]):
        raise HTTPException(404, f"barang_key '{barang_key}' tidak ditemukan. Lihat GET /barang.")


@app.get("/health", tags=["umum"])
def health():
    return {"status": "ok", "versi": VERSI}


@app.get("/unit", tags=["referensi"])
def daftar_unit():
    u = P().daftar_unit()
    return [{"unit_id": int(r.unit_id), "unit_nama": r.unit_nama} for r in u.itertuples()]


@app.get("/barang", tags=["referensi"])
def daftar_barang():
    b = P().daftar_barang()
    return [{"barang_key": r.barang_key_nama, "nama_barang": r.nama_barang, "kategori": r.kategori,
             "tipe_barang": r.tipe_barang, "harga": float(r.harga)} for r in b.itertuples()]


@app.get("/riwayat", tags=["referensi"])
def riwayat(unit_id: int = Query(...), barang_key: str = Query(...)):
    _cek(unit_id, barang_key)
    r = P().riwayat(unit_id, barang_key)
    return [{"tanggal": x.date.strftime("%Y-%m-%d"), "periode": int(x.periode_urut), "tipe_pengajuan": x.tipe_pengajuan,
             "semester": x.semester, "ujian": x.ujian, "jumlah_diajukan": int(x.jumlah_diajukan),
             "jumlah_disetujui": int(x.jumlah_disetujui)} for x in r.itertuples()]


@app.post("/prediksi/rekomendasi", response_model=RekomendasiRes, tags=["prediksi"],
          summary="Rekomendasi jumlah pengajuan (sisi user)")
def rekomendasi(req: Konteks):
    _cek(req.unit_id, req.barang_key)
    h = P().rekomendasi_user(req.unit_id, req.barang_key, req.semester, req.tipe_pengajuan, req.ujian, req.bulan)
    jumlah = max(int(round(h["jumlah"])), 0)
    sumber = "unit_barang" if h["punya_hist_ub"] else ("barang" if h["punya_hist_b"] else "tidak_ada")
    catatan = {"unit_barang": f"Berdasarkan {h['n_ub']} pengajuan sebelumnya oleh unit ini untuk barang ini.",
               "barang": "Unit belum pernah mengajukan barang ini; saran memakai riwayat barang di unit lain, kurang tepat.",
               "tidak_ada": "Tidak ada riwayat untuk barang ini; saran sangat kasar."}[sumber]
    return RekomendasiRes(unit_id=req.unit_id, barang_key=req.barang_key, nama_barang=str(h["barang"]["nama_barang"]),
                          jumlah_disarankan=jumlah, rata_rata_riwayat=round(h["baseline"], 2), harga_satuan=h["harga"],
                          perkiraan_biaya=jumlah * h["harga"], punya_riwayat_unit_barang=bool(h["punya_hist_ub"]),
                          jumlah_pengajuan_sebelumnya=h["n_ub"], sumber_riwayat=sumber, catatan=catatan)


@app.post("/prediksi/tinjauan", response_model=TinjauanRes, tags=["prediksi"],
          summary="Tinjauan pengajuan (sisi admin): perkiraan ACC dan kemungkinan dipangkas")
def tinjauan(req: TinjauanReq):
    _cek(req.unit_id, req.barang_key)
    h = P().tinjauan_admin(req.unit_id, req.barang_key, req.semester, req.tipe_pengajuan, req.ujian, req.bulan,
                           req.jumlah_diajukan)
    acc = int(round(min(max(h["acc"], 0), req.jumlah_diajukan)))
    ditandai = h["prob_dipangkas"] >= h["ambang"]
    catatan = ("Ditandai kemungkinan dipangkas; layak ditinjau lebih dulu. " if ditandai
               else "Tidak ditandai; pola sejalan dengan yang biasanya disetujui penuh. ")
    catatan += "Ini peringatan, bukan keputusan; sekitar separuh tanda bisa keliru."
    return TinjauanRes(unit_id=req.unit_id, barang_key=req.barang_key, nama_barang=str(h["barang"]["nama_barang"]),
                       jumlah_diajukan=req.jumlah_diajukan, jumlah_disetujui_diperkirakan=acc,
                       rasio_disetujui=round(h["rasio"], 4), kemungkinan_dipangkas=round(h["prob_dipangkas"], 4),
                       ditandai_dipangkas=bool(ditandai), ambang=float(h["ambang"]),
                       estimasi_biaya_diajukan=h["estimasi_biaya"], rata_rata_riwayat=round(h["hist_avg"], 2), catatan=catatan)


@app.get("/model/info", tags=["umum"], summary="Algoritma dan metrik validasi model yang dipakai")
def info_model():
    p = P()
    bersih = lambda m: {k: (round(float(v), 4) if isinstance(v, (int, float)) else v) for k, v in (m or {}).items()}
    return {
        "rekomendasi_user": {"algoritma": p.m_user["nama"], "target": p.m_user.get("tipe_target"), "metrik_validasi": bersih(p.m_user.get("metrik_lopo"))},
        "tinjauan_admin_jumlah": {"algoritma": p.m_admin["nama"], "target": p.m_admin.get("tipe_target"), "metrik_validasi": bersih(p.m_admin.get("metrik_lopo"))},
        "tinjauan_admin_dipangkas": {"algoritma": p.m_klas["nama"], "ambang": p.m_klas.get("ambang"), "metrik_validasi": bersih(p.m_klas.get("metrik_cv_unit"))},
        "keterbatasan": ["Sekitar 90% data berasal dari satu periode pengajuan.",
                         "Regresi jumlah hanya memakai pengajuan biasa (katalog); klasifikasi menyertakan barang 'lainnya' saat pelatihan.",
                         "Hasil berupa saran pendukung keputusan."],
    }
