"""Aplikasi web prediksi kebutuhan perlengkapan. Jalankan:  streamlit run app/app.py"""
from pathlib import Path
import sys
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prediksi import Prediktor, PROC

st.set_page_config(page_title="Prediksi Kebutuhan Perlengkapan", page_icon="📦", layout="wide")


@st.cache_resource
def muat():
    return Prediktor()


P = muat()
UNIT, BARANG = P.daftar_unit(), P.daftar_barang()
rp = lambda x: "Rp " + f"{x:,.0f}".replace(",", ".")

st.sidebar.title("📦 Prediksi Perlengkapan")
halaman = st.sidebar.radio("Menu", ["Rekomendasi Pengajuan (User)", "Tinjauan Pengajuan (Admin)", "Evaluasi Model"])
st.sidebar.caption("Prototipe skripsi. Model dilatih dari data pengajuan biasa (katalog); hasil berupa saran, bukan keputusan.")


def form_konteks(key):
    c1, c2 = st.columns(2)
    unit_nama = c1.selectbox("Unit", UNIT["unit_nama"], key=f"u{key}")
    barang_nama = c2.selectbox("Barang", BARANG["nama_barang"], key=f"b{key}")
    c3, c4, c5, c6 = st.columns(4)
    tipe = c3.selectbox("Tipe pengajuan", ["tahunan", "kelas", "ujian"], key=f"t{key}")
    sem = c4.selectbox("Semester", ["ganjil", "genap", "tahunan"], key=f"s{key}")
    ujian = c5.selectbox("Ujian", ["Default", "uts", "uas"], key=f"j{key}")
    bulan = c6.number_input("Bulan pengajuan", 1, 12, 9, key=f"m{key}")
    uid = int(UNIT.loc[UNIT["unit_nama"] == unit_nama, "unit_id"].iloc[0])
    bk = BARANG.loc[BARANG["nama_barang"] == barang_nama, "barang_key_nama"].iloc[0]
    return uid, bk, unit_nama, barang_nama, sem, tipe, ujian, int(bulan)


def tampil_riwayat(uid, bk):
    r = P.riwayat(uid, bk)
    st.markdown("**Riwayat unit ini untuk barang tersebut**")
    if r.empty:
        st.info("Unit ini belum pernah mengajukan barang tersebut. Saran bertumpu pada riwayat barang di unit lain.")
    else:
        r = r.assign(date=r["date"].dt.strftime("%d %b %Y"))
        st.dataframe(r.rename(columns={"date": "Tanggal", "periode_urut": "Periode", "tipe_pengajuan": "Tipe", "semester": "Semester",
                                       "ujian": "Ujian", "jumlah_diajukan": "Diajukan", "jumlah_disetujui": "Disetujui"}),
                     hide_index=True, use_container_width=True)


if halaman.startswith("Rekomendasi"):
    st.title("Rekomendasi Jumlah Pengajuan")
    st.write("Pilih unit dan barang. Model memberi saran jumlah yang sebaiknya diajukan berdasarkan riwayat pengajuan.")
    uid, bk, unit_nama, barang_nama, sem, tipe, ujian, bulan = form_konteks("user")
    if st.button("Tampilkan rekomendasi", type="primary"):
        h = P.rekomendasi_user(uid, bk, sem, tipe, ujian, bulan)
        jumlah = max(round(h["jumlah"]), 0)
        c1, c2, c3 = st.columns(3)
        c1.metric("Jumlah yang disarankan", f"{jumlah:,}".replace(",", "."))
        c2.metric("Rata-rata riwayat (pembanding)", f"{round(h['baseline']):,}".replace(",", "."))
        c3.metric("Perkiraan biaya", rp(jumlah * h["harga"]))
        if h["punya_hist_ub"]:
            st.success(f"Dasar saran: unit ini pernah mengajukan barang ini {h['n_ub']} kali.")
        elif h["punya_hist_b"]:
            st.warning("Unit ini belum pernah mengajukan barang ini. Saran memakai riwayat barang di unit lain, sehingga kurang tepat.")
        else:
            st.error("Tidak ada riwayat untuk barang ini. Saran sangat kasar.")
        tampil_riwayat(uid, bk)

elif halaman.startswith("Tinjauan"):
    st.title("Tinjauan Pengajuan untuk Admin")
    st.write("Masukkan pengajuan yang masuk. Model memperkirakan jumlah yang akan disetujui dan kemungkinan pengajuan dipangkas.")
    uid, bk, unit_nama, barang_nama, sem, tipe, ujian, bulan = form_konteks("admin")
    jml = st.number_input("Jumlah diajukan", min_value=1, value=20, step=1)
    if st.button("Tinjau pengajuan", type="primary"):
        h = P.tinjauan_admin(uid, bk, sem, tipe, ujian, bulan, int(jml))
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Diajukan", f"{int(jml):,}".replace(",", "."))
        c2.metric("Perkiraan disetujui", f"{round(h['acc']):,}".replace(",", "."), f"{round(h['acc'] - jml):+d}")
        c3.metric("Kemungkinan dipangkas", f"{h['prob_dipangkas']*100:.0f}%")
        c4.metric("Estimasi biaya diajukan", rp(h["estimasi_biaya"]))
        if h["prob_dipangkas"] >= h["ambang"]:
            st.warning("Pengajuan ini **ditandai** kemungkinan dipangkas. Layak ditinjau lebih dulu.")
        else:
            st.success("Tidak ditandai. Pola pengajuan sejalan dengan yang biasanya disetujui penuh.")
        if h["hist_avg"] > 0 and jml > 2 * h["hist_avg"]:
            st.info(f"Jumlah diajukan lebih dari 2x rata-rata riwayat ({round(h['hist_avg'])}).")
        st.caption("Catatan: tanda ini peringatan, bukan keputusan. Model klasifikasi dilatih dengan data yang menyertakan barang "
                   "di luar katalog, tempat sebagian besar pemangkasan terjadi. Untuk barang katalog, pemangkasan jarang (sekitar 3%), "
                   "sehingga kemungkinannya cenderung rendah. Sekitar separuh tanda bisa keliru.")
        tampil_riwayat(uid, bk)

else:
    st.title("Evaluasi Model")
    st.write("Ringkasan kinerja model. Semua angka berasal dari validasi pada data yang tidak dilihat model.")
    st.subheader("Rekomendasi jumlah pengajuan (Model 1)")
    f = PROC / "hasil_metrik_lopo_periode_kecil.csv"
    if f.exists():
        t = pd.read_csv(f)
        t = t[t["Sisi"].str.contains("User")].drop(columns="Sisi").set_index("Model")
        st.dataframe(t[["MAE vol<=100", "Galat relatif median", "R2", "R2 log"]].round(3))
        st.caption("Validasi leave-one-period-out di luar periode dominan. Semakin kecil MAE dan galat relatif, semakin baik.")
    st.subheader("Klasifikasi pengajuan dipangkas")
    f = PROC / "hasil_klasifikasi_biner.csv"
    if f.exists():
        t = pd.read_csv(f)
        t = t[t.iloc[:, 0].str.contains("Admin / unit")].set_index("Model")[["PR-AUC", "Precision", "Recall", "F1"]]
        st.dataframe(t.round(3))
        st.caption("Validasi silang per unit (unit baru). PR-AUC tebakan acak sekitar 0,18; aturan sederhana (barang lainnya dianggap dipangkas) mencapai 0,37.")
    st.subheader("Keterbatasan")
    st.markdown("""
- Sekitar 90% data berasal dari satu periode pengajuan, sehingga kemampuan untuk periode mendatang belum teruji.
- Pengajuan biasa hampir selalu disetujui penuh (96,6%); pemangkasan pada barang katalog jarang dan sulit diprediksi.
- Regresi jumlah (Model 1 dan 2) hanya memakai pengajuan biasa (katalog). Klasifikasi pemangkasan menyertakan barang "lainnya" saat pelatihan.
- Hasil berupa saran pendukung keputusan, bukan pengganti penilaian admin.
""")
