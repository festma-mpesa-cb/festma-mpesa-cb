import os
import sqlite3
from flask import Flask, request, jsonify

app = Flask(__name__)
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "c2b_inbox.db")
API_SECRET = os.environ.get("C2B_API_SECRET", "FESTMA_SECRET_2026")

def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("CREATE TABLE IF NOT EXISTS inbox (id INTEGER PRIMARY KEY AUTOINCREMENT, trans_id TEXT UNIQUE, trans_time TEXT, amount REAL, phone TEXT, payer TEXT, bill_ref TEXT, fetched INTEGER DEFAULT 0)")
    conn.commit(); conn.close()

@app.route("/mpesa/validation", methods=["POST"])
def mpesa_validation():
    return jsonify({"ResultCode": 0, "ResultDesc": "Accepted"})

@app.route("/", methods=["POST"])
@app.route("/mpesa/stk_callback", methods=["POST"])
@app.route("/mpesa/confirmation", methods=["POST"])
def mpesa_callback_all():
    init_db()
    data = request.get_json(silent=True) or {}
    conn = sqlite3.connect(DB_FILE)
    if "Body" in data and isinstance(data["Body"], dict) and "stkCallback" in data["Body"]:
        cb = data["Body"]["stkCallback"]
        if str(cb.get("ResultCode")) == "0":
            items = (cb.get("CallbackMetadata") or {}).get("Item") or []
            meta = {str(x.get("Name")): x.get("Value") for x in items if isinstance(x, dict)}
            tid = str(meta.get("MpesaReceiptNumber", "")).strip().upper()
            amt = float(meta.get("Amount", 0) or 0)
            ph = str(meta.get("PhoneNumber", "")).strip()
            tt = str(meta.get("TransactionDate", "")).strip()
            if tid:
                conn.execute("INSERT OR IGNORE INTO inbox (trans_id, trans_time, amount, phone, payer, bill_ref) VALUES (?, ?, ?, ?, ?, ?)", (tid, tt, amt, ph, "", "STK_PUSH"))
    elif data.get("TransID"):
        tid = str(data.get("TransID", "")).strip().upper()
        amt = float(data.get("TransAmount", 0) or 0)
        ph = str(data.get("MSISDN", "")).strip()
        fn = str(data.get("FirstName", "")).strip()
        tt = str(data.get("TransTime", "")).strip()
        br = str(data.get("BillRefNumber", "")).strip()
        if tid:
            conn.execute("INSERT OR IGNORE INTO inbox (trans_id, trans_time, amount, phone, payer, bill_ref) VALUES (?, ?, ?, ?, ?, ?)", (tid, tt, amt, ph, fn, br))
    conn.commit(); conn.close()
    return jsonify({"ResultCode": 0, "ResultDesc": "Success"})

@app.route("/mpesa/unclaimed", methods=["GET"])
@app.route("/feed", methods=["GET"])
def mpesa_unclaimed():
    if request.headers.get("X-Api-Key", "") != API_SECRET:
        return jsonify({"error": "Unauthorized"}), 401
    init_db()
    conn = sqlite3.connect(DB_FILE)
    rows = conn.execute("SELECT trans_id, trans_time, amount, phone, payer, bill_ref FROM inbox WHERE fetched = 0 ORDER BY id DESC LIMIT 100").fetchall()
    conn.execute("UPDATE inbox SET fetched = 1 WHERE fetched = 0")
    conn.commit(); conn.close()
    return jsonify([{"TransID": r[0], "TransTime": r[1], "TransAmount": r[2], "MSISDN": r[3], "FirstName": r[4], "BillRefNumber": r[5]} for r in rows])

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
