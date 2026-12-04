import os
from pathlib import Path
from uuid import uuid4

from flask import current_app
from werkzeug.utils import secure_filename

ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _matches_image_signature(extension, content):
    if extension in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    return (
        extension == ".webp"
        and len(content) >= 12
        and content[:4] == b"RIFF"
        and content[8:12] == b"WEBP"
    )


def store_source_photo(upload):
    if upload is None or not upload.filename:
        return None

    safe_name = secure_filename(upload.filename)
    extension = Path(safe_name).suffix.lower()
    if not safe_name or extension not in ALLOWED_PHOTO_EXTENSIONS:
        raise ValueError("Foto harus berformat JPG, JPEG, PNG, atau WebP.")

    max_bytes = current_app.config["SOURCE_PHOTO_MAX_BYTES"]
    content = upload.stream.read(max_bytes + 1)
    if not content:
        raise ValueError("File foto kosong.")
    if len(content) > max_bytes:
        raise ValueError("Ukuran foto maksimal 5 MB.")
    if not _matches_image_signature(extension, content):
        raise ValueError("Isi file tidak sesuai dengan format gambar yang dipilih.")

    filename = f"{uuid4().hex}{extension}"
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    absolute_path = os.path.join(upload_folder, filename)
    try:
        with open(absolute_path, "xb") as image_file:
            image_file.write(content)
    except OSError:
        if os.path.exists(absolute_path):
            os.remove(absolute_path)
        raise
    return f"uploads/{filename}"


def remove_source_photo(photo_path):
    if not photo_path or not photo_path.startswith("uploads/"):
        return
    upload_folder = os.path.abspath(current_app.config["UPLOAD_FOLDER"])
    absolute_path = os.path.abspath(
        os.path.join(upload_folder, os.path.basename(photo_path))
    )
    if os.path.dirname(absolute_path) == upload_folder and os.path.exists(absolute_path):
        os.remove(absolute_path)
