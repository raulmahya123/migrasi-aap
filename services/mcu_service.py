from flask import Blueprint, request, jsonify
import os
import pandas as pd

from core.db import get_connection
from migrations.mcu.utils import load_file_mcu, VALID_COLUMNS_MCU

mcu_bp = Blueprint("mcu", __name__)
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@mcu_bp.route("/upload", methods=["POST"])
def upload_mcu():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files["file"]
    path = os.path.join(UPLOAD_FOLDER, f.filename)
    f.save(path)

    try:
        df = load_file_mcu(path)  # <-- sudah normalisasi + parse tanggal

        # jaga-jaga kolom lengkap + urut
        for c in VALID_COLUMNS_MCU:
            if c not in df.columns:
                df[c] = None
        df = df[VALID_COLUMNS_MCU]

        conn = get_connection()
        cur = conn.cursor()

        placeholders = ", ".join(["?"] * len(df.columns))
        sql = f"INSERT INTO data_mcu ({','.join(df.columns)}) VALUES ({placeholders})"

        inserted = 0
        for _, row in df.iterrows():
            params = tuple((v if (pd.notna(v) and str(v).strip() != "") else None) for v in row)
            cur.execute(sql, params)
            inserted += 1

        conn.commit()
        conn.close()
        return jsonify({"message": "MCU Data inserted successfully", "rows": inserted})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
