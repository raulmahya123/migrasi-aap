from flask import Blueprint, request, jsonify
import os
import pandas as pd

from core.db import get_connection
from migrations.production.utils import load_file_production, PRODUCTION_COLUMNS

production_bp = Blueprint("production", __name__)
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

TABLE_NAME = "production_data"
TABLE_SCHEMA = "dbo"

def _get_existing_columns(cur, table=TABLE_NAME, schema=TABLE_SCHEMA):
    cur.execute("""
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?
    """, (schema, table))
    return [row[0] for row in cur.fetchall()]

@production_bp.route("/upload", methods=["POST"])
def upload_production():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files["file"]
    path = os.path.join(UPLOAD_FOLDER, f.filename)
    f.save(path)

    try:
        df = load_file_production(path)  # ⬅️ sudah NO-NULL dari utils

        conn = get_connection()
        cur = conn.cursor()
        existing = _get_existing_columns(cur)

        # Kolom yang ada di tabel dan di DF
        use_cols = [c for c in PRODUCTION_COLUMNS if c in existing]
        if not use_cols:
            conn.close()
            return jsonify({"error": "Tidak ada kolom yang cocok dengan tabel DB."}), 400

        df = df.reindex(columns=use_cols)

        # Build SQL
        col_list = [f"[{c}]" for c in use_cols]
        placeholders = ", ".join(["?"] * len(use_cols))
        full_table = f"{TABLE_SCHEMA}.{TABLE_NAME}"
        sql = f"INSERT INTO {full_table} ({','.join(col_list)}) VALUES ({placeholders})"

        # Fast executemany (lebih cepat untuk puluhan ribu baris)
        cur.fast_executemany = True
        data = []
        for _, row in df.iterrows():
            params = []
            for c in use_cols:
                v = row[c]
                # Pastikan benar-benar NO-NULL:
                if v is None:
                    # fallback akhir: isi default per tipe yang aman
                    if c in {"prod_date"}:
                        from datetime import date; v = date(1900,1,1)
                    elif c in {"start_time","end_time"}:
                        from datetime import datetime; v = datetime(1900,1,1,0,0,0)
                    elif c in {"smu_start","smu_end","total_smu","smu_initial","smu_final","smu_difference","time_duration"}:
                        v = 0.0
                    else:
                        v = ""
                params.append(v)
            data.append(tuple(params))

        if data:
            cur.executemany(sql, data)

        conn.commit()
        conn.close()

        return jsonify({
            "message": "Production Data inserted successfully (NO-NULL)",
            "rows": len(data),
            "used_columns": use_cols,
            "preview": df.head(3).to_dict(orient="records")
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
