from flask import Flask
from services.mcu_service import mcu_bp
from services.master_service import master_bp
from services.production_service import production_bp

app = Flask(__name__)
app.register_blueprint(mcu_bp, url_prefix="/mcu")
app.register_blueprint(master_bp, url_prefix="/master")
app.register_blueprint(production_bp, url_prefix="/production")

if __name__ == "__main__":
    app.run(debug=True, port=5000)
