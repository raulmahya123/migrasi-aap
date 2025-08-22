import re
import pandas as pd

MASTER_COLUMNS = [
    "status", "remark", "id_unit", "nama_operator",
    "jabatan", "nik", "kode_activity", "type"
]

# Normalisasi string header ke bentuk kanonik
def _canon(s: str) -> str:
    s = str(s).strip().lower()
    s = s.replace("\n", " ")
    s = re.sub(r"\s+", " ", s)
    s = s.replace(" ", "")
    s = s.replace("_", "")
    return s

CANON_MAP = {
    _canon("Status"):          "status",
    _canon("Remark"):          "remark",
    _canon("Kode Remark"):     "remark",
    _canon("ID UNIT"):         "id_unit",
    _canon("UNIT"):            "id_unit",
    _canon("NAMA OPERATOR"):   "nama_operator",
    _canon("OPERATOR"):        "nama_operator",
    _canon("JABATAN"):         "jabatan",
    _canon("NIK"):             "nik",
    _canon("Kode Activity"):   "kode_activity",
    _canon("Activity Code"):   "kode_activity",
    _canon("TYPE"):            "type",
    _canon("Tipe"):            "type",
}

def _clean_str(x):
    if x is None: return None
    s = str(x).strip()
    return s or None

def _clean_upper(x):
    s = _clean_str(x)
    return s.upper() if s else None

def _clean_nik(x):
    if x is None: return None
    digits = re.sub(r"\D", "", str(x))
    return digits or None

def _read_csv(path, **kw):  # dtype=str penting
    return pd.read_csv(path, dtype=str, keep_default_na=False, **kw)

def _read_xlsx(path, **kw):
    return pd.read_excel(path, dtype=str, **kw)

def _best_read(path: str) -> pd.DataFrame:
    # Coba 2 cara: tanpa skiprows dan skiprows=3 (banyak file KPI header di baris 4)
    readers = []
    if path.lower().endswith(".csv"):
        readers = [lambda: _read_csv(path),
                   lambda: _read_csv(path, skiprows=3)]
    elif path.lower().endswith(".xlsx"):
        readers = [lambda: _read_xlsx(path),
                   lambda: _read_xlsx(path, skiprows=3)]
    else:
        raise ValueError("Unsupported file format (.csv/.xlsx only)")

    best_df, best_score = None, -1
    for read in readers:
        try:
            df = read()
            # pastikan nama kolom string
            df.columns = df.columns.map(str)
            # skor = berapa banyak kolom target yang terdeteksi
            canon_cols = [_canon(c) for c in df.columns]
            hits = sum(1 for c in canon_cols if c in CANON_MAP)
            if hits > best_score:
                best_df, best_score = df, hits
        except Exception:
            continue
    if best_df is None:
        raise ValueError("Failed to read file (csv/xlsx).")
    return best_df

def _map_headers(df: pd.DataFrame) -> pd.DataFrame:
    # drop kolom 'Unnamed' (jika ada)
    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")].copy()
    # bangun mapping dinamis berdasar bentuk kanonik
    mapping = {}
    for c in df.columns:
        canon = _canon(c)
        if canon in CANON_MAP:
            mapping[c] = CANON_MAP[canon]
    df = df.rename(columns=mapping)
    # pastikan semua kolom target ada
    for col in MASTER_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[MASTER_COLUMNS]

def _clean_values(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["status"]        = df["status"].map(_clean_upper)
    df["remark"]        = df["remark"].map(_clean_str)
    df["id_unit"]       = df["id_unit"].map(_clean_upper)
    df["nama_operator"] = df["nama_operator"].map(_clean_str)
    df["jabatan"]       = df["jabatan"].map(_clean_upper)
    df["nik"]           = df["nik"].map(_clean_nik)
    df["kode_activity"] = df["kode_activity"].map(_clean_upper)
    df["type"]          = df["type"].map(_clean_upper)

    # drop baris yang benar-benar kosong pada 8 kolom
    df = df.dropna(how="all", subset=MASTER_COLUMNS)
    # optional: dedupe
    df = df.drop_duplicates(subset=MASTER_COLUMNS, keep="first")
    return df

def load_file_master(path: str) -> pd.DataFrame:
    raw = _best_read(path)
    df = _map_headers(raw)
    df = _clean_values(df)
    return df
