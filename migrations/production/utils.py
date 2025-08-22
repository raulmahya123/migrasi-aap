# production_loader.py
# Loader data produksi: NO-NULL, alias header fleksibel, angka lokal, jam+tanggal,
# turunan durasi/SMU. Mendukung multi-sheet (xlsx/xls/xlsb) & CSV "rewel".

from __future__ import annotations
import re
from typing import List, Dict, Iterable, Optional
import pandas as pd
from dateutil import parser
from datetime import datetime, date, time
import os

# ====== Konfigurasi debug ======
DEBUG_READ = False  # set True untuk melihat info baca file/sheet

# ====== Skema target (nama kolom di DB) ====== 
PRODUCTION_COLUMNS: List[str] = [
    "class","project_id","prod_date","shift_id","service","equipment_id",
    "serial_number","equipment_model","smu_start","smu_end","total_smu",
    "smu_initial","smu_final","smu_difference","start_time","end_time",
    "status","reason","time_duration","event_detail_remarks",
    "equipment_remarks","operator_sn","operator_name","actual_prod_id",
    "actual_eqp_event_detail_id","group","group2"
]

# Numerik float
FLOAT_COLS = {
    "smu_start","smu_end","total_smu","smu_initial","smu_final",
    "smu_difference","time_duration"
}

# Tanggal / DateTime
DATE_COLS = {"prod_date"}
DATETIME_COLS = {"start_time","end_time"}

# Default NO-NULL
DEFAULT_DATE = date(1900, 1, 1)
DEFAULT_DT   = datetime(1900, 1, 1, 0, 0, 0)

# Nilai yang dianggap kosong
_NA_MARKERS = {
    "", " ", "  ", " - ", "-", "na", "n/a", "null", "none", "nan",
    "#n/a", "#na", "#ref!", "#value!", "#div/0!", "#name?"
}

# ====== Util dasar ======
def _normkey(s: str) -> str:
    """Normalisasi nama kolom: lower + hapus non-alfanumerik."""
    return re.sub(r"[^a-z0-9]", "", s.lower())

def _is_na(x) -> bool:
    if x is None:
        return True
    s = str(x).strip()
    return s.lower() in _NA_MARKERS

def _to_text(x) -> str:
    return "" if _is_na(x) else str(x).strip()

def _to_float(x) -> float:
    if _is_na(x):
        return 0.0
    s = str(x).strip()
    s = s.replace("Rp", "").replace("IDR", "").replace(" ", "")
    # 1.234,56 -> 1234.56 ; 1,234.56 -> 1234.56 ; 18692,1 -> 18692.1
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0

def _to_date(x) -> date:
    if _is_na(x):
        return DEFAULT_DATE
    try:
        return parser.parse(str(x), dayfirst=True, fuzzy=True).date()
    except Exception:
        return DEFAULT_DATE

def _parse_time_only(x) -> Optional[time]:
    """Terima '06:00' / '6.00' / '06:00:30' -> time; selainnya None."""
    if _is_na(x):
        return None
    s = str(x).strip().replace(".", ":")
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
    if not m:
        return None
    hh = int(m.group(1)); mm = int(m.group(2)); ss = int(m.group(3) or 0)
    if 0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59:
        return time(hh, mm, ss)
    return None

def _to_datetime(prod_date_val, time_val):
    """Gabungkan jam-only dengan prod_date. Fallback ke parse umum. Gagal -> DEFAULT_DT."""
    d = prod_date_val if isinstance(prod_date_val, date) else _to_date(prod_date_val)
    # Jika sudah datetime, kembalikan (atau kombinasikan tanggal d jika tahun 1900)
    if isinstance(time_val, datetime):
        return time_val if time_val.year != 1900 or d == DEFAULT_DATE else datetime.combine(d, time_val.time())
    # Jam-only
    t = _parse_time_only(time_val)
    if d != DEFAULT_DATE and t is not None:
        return datetime.combine(d, t)
    # Coba parse bebas
    if not _is_na(time_val):
        try:
            dt = parser.parse(str(time_val), dayfirst=True, fuzzy=True)
            if dt.year == 1900 and d != DEFAULT_DATE:
                return datetime.combine(d, dt.time())
            return dt
        except Exception:
            pass
    return DEFAULT_DT

# ====== Pemetaan alias header (universal) ======
# Mulai dengan peta otomatis: nama target + versi tanpa underscore
_BASE_ALIAS = {_normkey(c): c for c in PRODUCTION_COLUMNS}
# Tambah sinonim umum dari lapangan
_BASE_ALIAS.update({
    # tanggal & shift
    "date": "prod_date",
    "proddate": "prod_date",
    "shift": "shift_id",

    # alat & operator
    "equipment": "equipment_id",
    "equipmentid": "equipment_id",
    "serialnumber": "serial_number",
    "equipmentmodel": "equipment_model",
    "operatorsn": "operator_sn",
    "operatorname": "operator_name",

    # smu
    "smustart": "smu_start",
    "smuend": "smu_end",
    "totalsmu": "total_smu",
    "smuinitial": "smu_initial",
    "smufinal": "smu_final",
    "smudifference": "smu_difference",

    # waktu & durasi
    "starttime": "start_time",
    "endtime": "end_time",
    "timeduration": "time_duration",

    # remarks
    "eventdetailremarks": "event_detail_remarks",
    "equipmentremarks": "equipment_remarks",

    # actual ids
    "actualprodid": "actual_prod_id",
    "actualeqpeventdetailid": "actual_eqp_event_detail_id",

    # group 2 variasi
    "group_2": "group2",
    "group 2": "group2",

    # variasi project
    "project": "project_id",
    "projectname": "project_id",
    "projectcode": "project_id",
    "projectid": "project_id",
    "site": "project_id",
    "pit": "project_id",
    "lokasi": "project_id",
    "location": "project_id",
})

def _apply_alias(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {}
    for c in list(df.columns):
        k = _normkey(c)
        if k in _BASE_ALIAS:
            target = _BASE_ALIAS[k]
            # Jangan menimpa kolom target yang sudah ada
            if target not in df.columns or c == target:
                rename_map[c] = target
    if rename_map:
        df = df.rename(columns=rename_map)
    return df

# ====== Reader universal (xlsx/xls/xlsb/csv) ======
def _read_any(path: str, skiprows: int = 0, header: int = 0) -> pd.DataFrame:
    """
    Membaca file:
      - .xlsx/.xls: gabung semua sheet (sheet_name=None)
      - .xlsb: butuh 'pyxlsb' -> gabung semua sheet
      - .csv: engine='python' + auto-coba delimiter [',',';','\\t']
    """
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in ("xlsx", "xls"):
        sheets = pd.read_excel(path, sheet_name=None, dtype=str, header=header, skiprows=skiprows)
        if DEBUG_READ:
            print(f"[READ] Excel sheets: {list(sheets.keys())}")
            for nm, dfx in sheets.items():
                print(f"  - {nm}: {dfx.shape}")
        return pd.concat(sheets.values(), ignore_index=True) if sheets else pd.DataFrame()

    if ext == "xlsb":
        try:
            sheets = pd.read_excel(path, sheet_name=None, dtype=str, header=header, skiprows=skiprows, engine="pyxlsb")
        except Exception as e:
            raise RuntimeError("Membaca .xlsb butuh paket 'pyxlsb'. Install: pip install pyxlsb") from e
        if DEBUG_READ:
            print(f"[READ] XLSB sheets: {list(sheets.keys())}")
            for nm, dfx in sheets.items():
                print(f"  - {nm}: {dfx.shape}")
        return pd.concat(sheets.values(), ignore_index=True) if sheets else pd.DataFrame()

    # CSV
    last_err = None
    for sep in [None, ",", ";", "\t"]:
        try:
            df = pd.read_csv(
                path,
                dtype=str,
                keep_default_na=False,
                engine="python",
                sep=sep
            )
            if DEBUG_READ:
                used = sep if sep is not None else "auto"
                print(f"[READ] CSV sep={used} -> shape={df.shape}")
            return df
        except Exception as e:
            last_err = e
            continue
    raise last_err if last_err else RuntimeError("Gagal membaca file.")

# ====== Loader utama ======
def load_file_production(path: str, *, skiprows: int = 0, header: int = 0) -> pd.DataFrame:
    """Baca Excel/CSV, normalisasi, koersi tipe, dan hitung turunan. NO-NULL siap insert DB."""
    # 1) Baca file
    df = _read_any(path, skiprows=skiprows, header=header)
    if DEBUG_READ:
        print("[DEBUG] shape awal:", df.shape)

    if df is None or df.empty:
        # Pastikan tetap kembalikan skeleton dengan kolom target
        df = pd.DataFrame(columns=PRODUCTION_COLUMNS)

    # 2) Normalisasi header & alias
    df.columns = [str(c).strip() for c in df.columns]
    df = _apply_alias(df)

    # 3) Pastikan semua kolom target ada
    for c in PRODUCTION_COLUMNS:
        if c not in df.columns:
            df[c] = None
    df = df[PRODUCTION_COLUMNS].copy()
    if DEBUG_READ:
        print("[DEBUG] shape setelah seleksi kolom target:", df.shape)

    # 4) Koersi tipe dasar
    # 4a) teks
    text_cols = [c for c in PRODUCTION_COLUMNS if c not in (FLOAT_COLS | DATE_COLS | DATETIME_COLS)]
    for c in text_cols:
        df[c] = df[c].map(_to_text)

    # Rapikan project_id (spasi ganda)
    df["project_id"] = df["project_id"].str.replace(r"\s+", " ", regex=True).str.strip()

    # 4b) tanggal
    for c in DATE_COLS:
        df[c] = df[c].map(_to_date)

    # 4c) datetime: gabungkan jam-only + prod_date
    _prod_dates = df["prod_date"].copy()
    df["start_time"] = [ _to_datetime(d, v) for d, v in zip(_prod_dates, df["start_time"]) ]
    df["end_time"]   = [ _to_datetime(d, v) for d, v in zip(_prod_dates, df["end_time"]) ]

    # 4d) numerik (kecuali kolom turunan yang dihitung ulang)
    for c in FLOAT_COLS - {"smu_difference", "time_duration"}:
        df[c] = df[c].map(_to_float)

    # 5) Hitung turunan
    # 5a) smu_difference (hanya jika valid)
    def _calc_smu_diff(row):
        a, b = row["smu_start"], row["smu_end"]
        if a > 0 and b >= a:
            return round(b - a, 6)
        return 0.0
    df["smu_difference"] = df.apply(_calc_smu_diff, axis=1)

    # 5b) time_duration (jam) dari end-start jika kosong / 0
    def _calc_duration(row):
        raw = _to_float(row.get("time_duration", 0))
        if raw > 0:
            return raw
        st, et = row["start_time"], row["end_time"]
        if isinstance(st, datetime) and isinstance(et, datetime) and st != DEFAULT_DT and et != DEFAULT_DT and et >= st:
            dur = round((et - st).total_seconds() / 3600.0, 1)
            return dur if dur >= 0 else 0.0
        return 0.0
    df["time_duration"] = df.apply(_calc_duration, axis=1)

    return df

# ====== Helper untuk insert ke DB ======
def df_to_records(df: pd.DataFrame) -> List[Dict]:
    """
    Flatten DataFrame menjadi list[dict] sesuai PRODUCTION_COLUMNS.
    Pastikan tipe Python-primitive agar driver DB (pyodbc/pymssql) aman.
    """
    out: List[Dict] = []
    for _, row in df.iterrows():
        rec: Dict = {}
        for c in PRODUCTION_COLUMNS:
            v = row[c]
            if c in FLOAT_COLS:
                v = float(v) if not pd.isna(v) else 0.0
            elif c in DATE_COLS:
                v = v if isinstance(v, date) else _to_date(v)
            elif c in DATETIME_COLS:
                v = v if isinstance(v, datetime) else DEFAULT_DT
            else:
                v = "" if v is None else str(v)
            rec[c] = v
        out.append(rec)
    return out

# ====== (Opsional) Quick test run ======
if __name__ == "__main__":
    import sys
    # contoh: python production_loader.py production_sample.xlsx
    p = sys.argv[1] if len(sys.argv) > 1 else "production_sample.xlsx"
    # Jika header bukan baris pertama, sesuaikan skiprows/header di bawah.
    df = load_file_production(p, skiprows=0, header=0)
    print("Rows:", len(df))
    print("Preview (3 rows):", df.head(3).to_dict(orient="records"))
    # contoh pemakaian untuk insert:
    # records = df_to_records(df)
    # -> lalu lakukan executemany ke tabel [staging].[dbo].[production_data]
