# migrations/mcu/utils.py
import re
import pandas as pd
from dateutil import parser

VALID_COLUMNS_MCU = [
    "no","no_surat_mcu","nama_peserta","no_tlp","jabatan","dept",
    "nik_ktp","ttl","usia","lokasi_mcu","jenis_pemeriksaan","tgl_mcu",
    "hasil_mcu","review_ptp","remarks","tanggal_konsultasi",
    "fu_konsultasi1","fu_konsultasi2","fu_konsultasi3","fu_konsultasi4",
    "tgl_mobilisasi","status","keterangan","no_transaksi","no_inv",
    "jumlah_tagihan","status2"
]

# Mapping eksplisit untuk header yang sudah dinormalisasi (lower, tanpa spasi/underscore)
MAP_MCU = {
    "no": "no",
    "nosuratpengantarmcu": "no_surat_mcu",
    "namapeserta": "nama_peserta",
    "notlp": "no_tlp",
    "jabatan": "jabatan",
    "dept": "dept",
    "niktkp": "nik_ktp",
    "ttl": "ttl",
    "usia": "usia",
    "lokasimcu": "lokasi_mcu",
    "jenispemeriksaan": "jenis_pemeriksaan",

    # variasi tgl mcu
    "tglmcu(clickjanganmanual)": "tgl_mcu",
    "tglmcu(click_jangan_manual)": "tgl_mcu",
    "tglmcu": "tgl_mcu",

    # hasil mcu tirta medica
    "mcu(tirtamedica)": "hasil_mcu",

    "reviewptp": "review_ptp",
    "remarkshasilkonsultasiptp": "remarks",
    "tanggalkonsultasi": "tanggal_konsultasi",
    "fukonsultasi1(clickjanganmanual)": "fu_konsultasi1",
    "fukonsultasi2(clickjanganmanual)": "fu_konsultasi2",
    "fukonsultasi3(clickjanganmanual)": "fu_konsultasi3",
    "fukonsultasi4(clickjanganmanual)": "fu_konsultasi4",
    "tglmobilisasi(clickjanganmanual)": "tgl_mobilisasi",
    "status": "status",
    "keterangan": "keterangan",
    "notransaksi": "no_transaksi",
    "noinv.": "no_inv",
    "jumlahtagihan": "jumlah_tagihan",
    "status.1": "status2",
}

def _normalize_headers(cols):
    fixed = []
    for c in cols:
        c = str(c).strip().lower().replace("\n", " ")
        c = re.sub(r"\s+", " ", c)   # rapikan spasi ganda
        c = c.replace(" ", "")       # hapus spasi
        c = c.replace("_", "")       # hapus underscore (biar match MAP_MCU di atas)
        fixed.append(c)
    return fixed

def _parse_date_to_string(val):
    """Kembalikan 'DD Month YYYY' (contoh: '25 August 2025')."""
    if val is None or str(val).strip() == "":
        return None
    try:
        dt = parser.parse(str(val), dayfirst=True, fuzzy=True)
        return dt.strftime("%d %B %Y")
        # NOTE: kalau kolom DB tipe DATE, ganti ke: return dt.strftime("%Y-%m-%d")
    except Exception:
        return None

def normalize_headers_mcu(df: pd.DataFrame) -> pd.DataFrame:
    # buang kolom Unnamed
    df = df.loc[:, ~df.columns.str.contains(r'^Unnamed')].copy()

    # normalisasi header → mapping eksplisit
    df.columns = _normalize_headers(df.columns)
    df = df.rename(columns=MAP_MCU)

    # fallback regex: tglmcu* → tgl_mcu, mcu*tirtamedica* → hasil_mcu
    extra_map = {}
    for c in df.columns:
        if c not in VALID_COLUMNS_MCU:
            if re.fullmatch(r"tglmcu.*", c):
                extra_map[c] = "tgl_mcu"
            elif re.fullmatch(r"mcu.*tirtamedica.*", c):
                extra_map[c] = "hasil_mcu"
    if extra_map:
        df = df.rename(columns=extra_map)

    # pastikan semua kolom ada & urut
    for col in VALID_COLUMNS_MCU:
        if col not in df.columns:
            df[col] = None
    df = df[VALID_COLUMNS_MCU]
    return df

def clean_dates_mcu(df: pd.DataFrame) -> pd.DataFrame:
    date_cols = [
        "tgl_mcu","tanggal_konsultasi",
        "fu_konsultasi1","fu_konsultasi2","fu_konsultasi3","fu_konsultasi4",
        "tgl_mobilisasi"
    ]
    for col in date_cols:
        if col in df.columns:
            df[col] = df[col].apply(_parse_date_to_string)
    return df

def load_file_mcu(file_path: str) -> pd.DataFrame:
    # baca file (CSV/XLSX) mulai baris ke-4 (skiprows=3), dtype=str agar stabil
    if file_path.lower().endswith(".csv"):
        raw = pd.read_csv(file_path, skiprows=3, dtype=str, keep_default_na=False)
    elif file_path.lower().endswith(".xlsx"):
        raw = pd.read_excel(file_path, skiprows=3, dtype=str)
    else:
        raise ValueError("Unsupported file format (only .csv/.xlsx)")

    df = normalize_headers_mcu(raw)
    df = clean_dates_mcu(df)  # ⬅️ pastikan tanggal diparse di sini
    return df
