import os

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import User, WaterQualityParameter


MASTER_PARAMETERS = (
    {
        "code": "ph",
        "name": "pH",
        "unit": "",
        "minimum": 6.5,
        "maximum": 8.5,
        "reference": "Preset air minum AquaTrace, Permenkes No. 2 Tahun 2023",
    },
    {
        "code": "turbidity",
        "name": "Kekeruhan",
        "unit": "NTU",
        "minimum": None,
        "maximum": 3.0,
        "reference": "Preset air minum AquaTrace, Permenkes No. 2 Tahun 2023",
    },
    {
        "code": "tds",
        "name": "Total Dissolved Solids (TDS)",
        "unit": "mg/L",
        "minimum": None,
        "maximum": 300.0,
        "reference": "Preset air minum AquaTrace, Permenkes No. 2 Tahun 2023",
    },
    {
        "code": "residual_chlorine",
        "name": "Sisa Klorin",
        "unit": "mg/L",
        "minimum": 0.2,
        "maximum": 0.5,
        "reference": (
            "Nilai awal AquaTrace; verifikasi terhadap regulasi dan "
            "pedoman terbaru sebelum penggunaan operasional"
        ),
    },
)


def _admin_settings(environ):
    email = environ.get("ADMIN_EMAIL", "").strip().lower()
    name = environ.get("ADMIN_NAME", "").strip()
    password = environ.get("ADMIN_PASSWORD", "")
    missing = [
        key
        for key, value in (
            ("ADMIN_EMAIL", email),
            ("ADMIN_NAME", name),
            ("ADMIN_PASSWORD", password),
        )
        if not value
    ]
    if missing:
        raise ValueError("Variabel wajib belum diisi: " + ", ".join(missing))
    local_part, separator, domain = email.partition("@")
    if not separator or not local_part or not domain or len(email) > 255:
        raise ValueError("ADMIN_EMAIL harus berupa alamat email yang valid.")
    if len(name) > 120:
        raise ValueError("ADMIN_NAME maksimal 120 karakter.")
    if len(password) < 12 or not password.strip():
        raise ValueError("ADMIN_PASSWORD harus memiliki minimal 12 karakter.")
    return email, name, password


def initialize_production_data(app, email, name, password):
    with app.app_context():
        with db.session.begin():
            admin = User.query.filter_by(email=email).one_or_none()
            created_admin = admin is None
            if admin is None:
                admin = User(
                    email=email,
                    nama=name,
                    password_hash=generate_password_hash(password),
                    role="admin",
                    aktif=True,
                )
                db.session.add(admin)
            elif admin.role != "admin" or not admin.aktif:
                raise ValueError(
                    "ADMIN_EMAIL sudah digunakan akun non-admin atau nonaktif; "
                    "gunakan email admin yang belum terpakai."
                )

            for values in MASTER_PARAMETERS:
                parameter = WaterQualityParameter.query.filter_by(
                    code=values["code"]
                ).one_or_none()
                if parameter is None:
                    parameter = WaterQualityParameter(code=values["code"])
                    db.session.add(parameter)
                parameter.name = values["name"]
                parameter.unit = values["unit"]
                parameter.minimum = values["minimum"]
                parameter.maximum = values["maximum"]
                parameter.reference = values["reference"]

    return created_admin


def main():
    load_dotenv()
    try:
        email, name, password = _admin_settings(os.environ)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    app = create_app()
    created_admin = initialize_production_data(app, email, name, password)
    status = "dibuat" if created_admin else "sudah tersedia"
    print(f"Akun admin {status}; {len(MASTER_PARAMETERS)} parameter master tersedia.")


if __name__ == "__main__":
    main()
