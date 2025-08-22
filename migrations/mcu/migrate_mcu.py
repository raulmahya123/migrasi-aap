import os
import re
import pandas as pd
from flask import Flask, request, jsonify
from core.db import get_connection
from dateutil import parser
from datetime import datetime

app = Flask(__name__)
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

VALID_COLUMNS_MCU = [
    "no","no_surat_mcu","nama_peserta","no_tlp","jabatan","dept",
    "nik_ktp","ttl","usia","lokasi_mcu","jenis_pemeriksaan","tgl_mcu",
    "hasil_mcu","review_ptp","remarks","tanggal_konsultasi",
    "fu_konsultasi1","fu_konsultasi2","fu_konsultasi3","fu_konsultasi4",
    "tgl_mobilisasi","status","keterangan","no_transaksi","no_inv",
    "jumlah_tagihan","status2"
]

def parse_date_safe(val):
    """
    Parse berbagai format tanggal dan kembalikan string 'DD Month YYYY',
    mis. '25 August 2025'. Jika ingin simpan ke kolom DATE, ubah ke '%Y-%m-%d'.
    """
    if val is None or str(val).strip() == "":
        return None
    try:
        s = str(val).replace("\n", " ").replace("\r", " ").strip()
        dt = parser.parse(s, dayfirst=True, fuzzy=True)  # dayfirst penting utk 25/08/2025
        return dt.strftime("%d %B %Y")  # -> '25 August 2025'
        # Jika kolom DB tipe DATE: return dt.strftime("%Y-%m-%d")
    except Exception:
        return None

def to_amount(val):
    if val is None or str(val).strip() == "":
        return None
    s = str(val).replace("Rp","").replace(".","").replace(",","").strip()
    return float(s) if re.search(r"\d", s) else None

def clean_phone(val):
    if val is None:
        return None
    s = re.sub(r"\s+","", str(val).strip())
    return s or None

def clean_nik(val):
    # ambil digit saja; '125' dianggap placeholder -> None
    if val is None:
        return None
    digits = re.sub(r"\D","", str(val).strip())
    return None if digits in ("","125") else digits

def clean_usia(val):
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or not re.fullmatch(r"\d+", s) or s == "125":
        return None
    try:
        return int(s)
    except:
        return None

def row_is_blank(row: pd.Series) -> bool:
    # true jika baris kosong total
    joined = "".join(row.fillna("").astype(str).map(lambda x: x.strip()))
    return joined == ""

def is_dummy_49_100(row: pd.Series) -> bool:
    # drop baris no 49..100 jika selain 'no' kosong semua
    try:
        n = int(str(row.get("no") or "").strip())
    except:
        return False
    if 49 <= n <= 100:
        non_key = row.drop(labels=["no"])
        return row_is_blank(non_key)
    return False

@app.route("/upload_mcu", methods=["POST"])
def upload_mcu():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files["file"]
    path = os.path.join(UPLOAD_FOLDER, f.filename)
    f.save(path)

    try:
        # Baca CSV mulai baris ke-4; simpan semua sebagai string agar stabil
        df = pd.read_csv(path, skiprows=3, dtype=str, keep_default_na=False)

        # Normalisasi header
        cols = []
        for c in df.columns:
            c = str(c).strip().lower().replace("\n"," ")
            c = re.sub(r"\s+"," ", c).replace(" ","_")
            c = re.sub(r"_\(", "(", c)
            c = re.sub(r"\)_", ")", c)
            cols.append(c)
        df.columns = cols

        # Mapping header → kolom tabel
        rename_map = {
            "no":"no",
            "no_surat_pengantar_mcu":"no_surat_mcu",
            "nama_peserta":"nama_peserta",
            "no_tlp":"no_tlp",
            "jabatan":"jabatan",
            "dept":"dept",
            "nik_ktp":"nik_ktp",
            "ttl":"ttl",
            "usia":"usia",
            "lokasi_mcu":"lokasi_mcu",
            "jenis_pemeriksaan":"jenis_pemeriksaan",
            "tgl_mcu(click_jangan_manual)":"tgl_mcu",
            "tgl_mcu_(click_jangan_manual)":"tgl_mcu",
            "mcu_(tirta_medica)":"hasil_mcu",
            "review_ptp":"review_ptp",
            "remarks_hasil_konsultasi_ptp":"remarks",
            "tanggal_konsultasi":"tanggal_konsultasi",
            "fu_konsultasi_1(click_jangan_manual)":"fu_konsultasi1",
            "fu_konsultasi_2(click_jangan_manual)":"fu_konsultasi2",
            "fu_konsultasi_3(click_jangan_manual)":"fu_konsultasi3",
            "fu_konsultasi_4(click_jangan_manual)":"fu_konsultasi4",
            "tgl_mobilisasi(click_jangan_manual)":"tgl_mobilisasi",
            "status":"status",
            "keterangan":"keterangan",
            "no_transaksi":"no_transaksi",
            "no_inv.":"no_inv",
            "jumlah_tagihan":"jumlah_tagihan",
            "status.1":"status2"
        }
        df = df.rename(columns=rename_map)

        # Fallback regex utk variasi "hasil_mcu"
        pattern_hasil = re.compile(r"^mcu[_\s]*\(?tirta[_\s]*medica\)?\.?$")
        extra_map = {
            c: "hasil_mcu"
            for c in df.columns
            if c not in VALID_COLUMNS_MCU and pattern_hasil.fullmatch(c)
        }
        if extra_map:
            df = df.rename(columns=extra_map)

        # Pastikan kolom lengkap + urut
        for col in VALID_COLUMNS_MCU:
            if col not in df.columns:
                df[col] = None
        df = df[VALID_COLUMNS_MCU]

        # Buang baris kosong & dummy 49..100
        df = df.loc[~df.apply(row_is_blank, axis=1)]
        df = df.loc[~df.apply(is_dummy_49_100, axis=1)]

        # Cleaning nilai
        df["no_tlp"]  = df["no_tlp"].apply(clean_phone)
        df["nik_ktp"] = df["nik_ktp"].apply(clean_nik)
        df["usia"]    = df["usia"].apply(clean_usia)

        # Tanggal → simpan 'DD Month YYYY'
        for col in ["tgl_mcu","tanggal_konsultasi","fu_konsultasi1",
                    "fu_konsultasi2","fu_konsultasi3","fu_konsultasi4",
                    "tgl_mobilisasi"]:
            df[col] = df[col].apply(parse_date_safe)

        # Amount
        df["jumlah_tagihan"] = df["jumlah_tagihan"].apply(to_amount)

        # Insert ke DB
        conn = get_connection()
        cur = conn.cursor()

        placeholders = ", ".join(["?"] * len(df.columns))
        sql = f"INSERT INTO data_mcu ({','.join(df.columns)}) VALUES ({placeholders})"

        inserted = 0
        for _, row in df.iterrows():
            # treat NaN / "" as None
            params = tuple((v if (pd.notna(v) and str(v).strip() != "") else None) for v in row)
            cur.execute(sql, params)
            inserted += 1

        conn.commit()
        conn.close()

        return jsonify({"message":"MCU Data inserted successfully","rows":inserted})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    # Jika kamu sudah pakai arsitektur blueprint di services/, jalankan app.py saja.
    app.run(debug=True, port=5001)
