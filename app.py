import io
import json
import os
import random
import re
from flask import Flask, request, jsonify, send_file, session, render_template
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-secret")


def extract_drive_id(value: str) -> str:
    if not value:
        return ""
    value = value.strip()
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)|/d/([a-zA-Z0-9_-]+)|[?&]id=([a-zA-Z0-9_-]+)", value)
    if match:
        return next(g for g in match.groups() if g)
    return value

DRIVE_FOLDER_ID = extract_drive_id(os.environ.get("DRIVE_FOLDER_ID", ""))
SERVICE_ACCOUNT_FILE = os.environ.get("SERVICE_ACCOUNT_FILE", "service_account.json")
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

def get_drive_service():
    raw_json = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    if raw_json:
        info = json.loads(raw_json)
        creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    else:
        creds = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE, scopes=SCOPES
        )
    return build("drive", "v3", credentials=creds)

@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")

@app.route("/api/captcha", methods=["GET"])
def get_captcha():
    code = f"{random.randint(1000, 9999)}"
    session["captcha"] = code
    return jsonify({"captcha": code})

@app.route("/api/certificate", methods=["POST"])
def generate_certificate():
    if not DRIVE_FOLDER_ID:
        return jsonify({"error": "DRIVE_FOLDER_ID አልተዋቀረም።"}), 500

    data = request.get_json(silent=True) or {}
    traveler_id = (data.get("traveler_id") or "").strip().upper()
    captcha_input = (data.get("captcha") or "").strip()

    if not traveler_id or not captcha_input:
        return jsonify({"error": "Traveler ID እና Security Check ያስፈልጋሉ።"}), 400

    if captcha_input != session.get("captcha"):
        return jsonify({"error": "Security Check ቁጥር የተሳሳተ ነው።"}), 400

    session.pop("captcha", None)

    service = get_drive_service()
    query = (
        f"'{DRIVE_FOLDER_ID}' in parents "
        f"and name = '{traveler_id}.pdf' "
        f"and trashed = false"
    )
    results = service.files().list(q=query, fields="files(id, name)").execute()
    files = results.get("files", [])

    if not files:
        return jsonify({"error": "ሰርቲፊኬቱ አልተገኘም።"}), 404

    file_id = files[0]["id"]
    request_media = service.files().get_media(fileId=file_id)
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request_media)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    fh.seek(0)

    return send_file(
        fh,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{traveler_id}.pdf",
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
