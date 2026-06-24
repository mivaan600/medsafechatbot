"""
MedSafe WhatsApp Bot — Gupshup Webhook (Python / Flask)
────────────────────────────────────────────────────────
Setup:
    pip install flask requests python-dotenv
    python app.py

Then expose via: ngrok http 5000
Paste the ngrok URL as the callback in your Gupshup app settings.

Gupshup sends POST with form fields:
    type, payload (JSON string with sender.phone, payload.text)
We reply by calling Gupshup's outbound API.
"""

import os
import json
import time
import requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

GUPSHUP_API_KEY = os.getenv("GUPSHUP_API_KEY", "YOUR_GUPSHUP_API_KEY")
GUPSHUP_SOURCE  = os.getenv("GUPSHUP_SOURCE_NUMBER", "YOUR_REGISTERED_NUMBER")  # e.g. 919XXXXXXXXX
GUPSHUP_URL     = "https://api.gupshup.io/sm/api/v1/msg"

# ── In-memory sessions (use Redis/DB for production) ──
sessions = {}

# ── Translations ──
T = {
    "en": {
        "welcome": (
            "👋 Welcome to *MedSafe*!\n\n"
            "I help you report medicine side effects safely.\n"
            "Your information is private 🔒\n\n"
            "Reply with your language:\n"
            "1️⃣ English\n2️⃣ हिंदी\n3️⃣ मराठी"
        ),
        "askMedicine":   "💊 What is the name of the medicine you took?",
        "askSideEffect": "🤒 What side effect or problem did you notice?",
        "askWhen": (
            "📅 When did this problem start?\n\n"
            "1️⃣ Today\n2️⃣ Yesterday\n"
            "3️⃣ 2–3 days ago\n4️⃣ More than a week ago"
        ),
        "askSeverity": (
            "⚠️ How serious is the problem?\n\n"
            "1️⃣ 😐 Mild (a little discomfort)\n"
            "2️⃣ 😟 Moderate (affecting daily life)\n"
            "3️⃣ 😰 Severe (need doctor ASAP)\n"
            "4️⃣ 🤔 Not sure"
        ),
        "askHospital": (
            "🏥 Did you visit a hospital or doctor?\n\n"
            "1️⃣ Yes\n2️⃣ No\n3️⃣ Going soon"
        ),
        "askExtra": "📝 Anything else to add? (Reply *no* to finish)",
        "invalid":  "Please reply with the number shown (e.g. *1*, *2*, *3*)",
        "done":     "Thank you! Stay safe 💚\n\nTo file another report, type *hi*",
        "when_opts":  ["Today", "Yesterday", "2–3 days ago", "More than a week ago"],
        "sev_opts":   ["Mild", "Moderate", "Severe", "Not sure"],
        "hosp_opts":  ["Yes", "No", "Going soon"],
    },
    "hi": {
        "welcome": (
            "👋 *MedSafe* में आपका स्वागत है!\n\n"
            "दवाओं के दुष्प्रभाव रिपोर्ट करें।\n"
            "जानकारी गोपनीय रहेगी 🔒"
        ),
        "askMedicine":   "💊 आपने कौन सी दवा ली?",
        "askSideEffect": "🤒 आपको क्या तकलीफ हुई?",
        "askWhen":       "📅 तकलीफ कब शुरू हुई?\n\n1️⃣ आज\n2️⃣ कल\n3️⃣ 2-3 दिन पहले\n4️⃣ एक हफ्ते से ज़्यादा",
        "askSeverity":   "⚠️ तकलीफ कितनी गंभीर है?\n\n1️⃣ 😐 हल्की\n2️⃣ 😟 मध्यम\n3️⃣ 😰 गंभीर\n4️⃣ 🤔 पक्का नहीं",
        "askHospital":   "🏥 क्या आप डॉक्टर के पास गए?\n\n1️⃣ हाँ\n2️⃣ नहीं\n3️⃣ जाने वाला हूँ",
        "askExtra":      "📝 कुछ और जोड़ना है? (*नहीं* लिखें)",
        "invalid":       "कृपया दिखाया गया नंबर लिखें (जैसे *1*, *2*)",
        "done":          "धन्यवाद! स्वस्थ रहें 💚\n\nनई रिपोर्ट के लिए *hi* लिखें",
        "when_opts":  ["आज", "कल", "2-3 दिन पहले", "एक हफ्ते से ज़्यादा"],
        "sev_opts":   ["हल्की", "मध्यम", "गंभीर", "पक्का नहीं"],
        "hosp_opts":  ["हाँ", "नहीं", "जाने वाला हूँ"],
    },
    "mr": {
        "welcome": (
            "👋 *MedSafe* मध्ये आपले स्वागत!\n\n"
            "औषधांचे दुष्परिणाम नोंदवा.\n"
            "माहिती गोपनीय राहील 🔒"
        ),
        "askMedicine":   "💊 तुम्ही कोणतं औषध घेतलं?",
        "askSideEffect": "🤒 तुम्हाला काय त्रास झाला?",
        "askWhen":       "📅 त्रास केव्हा सुरू झाला?\n\n1️⃣ आज\n2️⃣ काल\n3️⃣ 2-3 दिवसांपूर्वी\n4️⃣ एका आठवड्यापूर्वी",
        "askSeverity":   "⚠️ त्रास किती गंभीर आहे?\n\n1️⃣ 😐 सौम्य\n2️⃣ 😟 मध्यम\n3️⃣ 😰 गंभीर\n4️⃣ 🤔 माहीत नाही",
        "askHospital":   "🏥 तुम्ही रुग्णालयात गेलात का?\n\n1️⃣ हो\n2️⃣ नाही\n3️⃣ लवकरच जाणार",
        "askExtra":      "📝 आणखी काही? (*नाही* लिहा)",
        "invalid":       "कृपया दाखवलेला नंबर लिहा (उदा. *1*, *2*)",
        "done":          "धन्यवाद! निरोगी राहा 💚\n\nनवीन अहवालासाठी *hi* लिहा",
        "when_opts":  ["आज", "काल", "2-3 दिवसांपूर्वी", "एका आठवड्यापूर्वी"],
        "sev_opts":   ["सौम्य", "मध्यम", "गंभीर", "माहीत नाही"],
        "hosp_opts":  ["हो", "नाही", "लवकरच जाणार"],
    },
}

def confirm_msg(lang, report, ref):
    labels = {
        "en": {"title":"Report Submitted!","med":"Medicine","side":"Side effect","when":"When","sev":"Severity","hosp":"Hospital","ref":"Reference","follow":"A healthcare worker may follow up.","emer":"Emergency? Call *112*"},
        "hi": {"title":"रिपोर्ट सबमिट हो गई!","med":"दवा","side":"तकलीफ","when":"कब","sev":"गंभीरता","hosp":"अस्पताल","ref":"संदर्भ","follow":"स्वास्थ्यकर्मी संपर्क कर सकते हैं।","emer":"आपातकाल में *112* पर कॉल करें"},
        "mr": {"title":"अहवाल सादर झाला!","med":"औषध","side":"त्रास","when":"केव्हा","sev":"गंभीरता","hosp":"रुग्णालय","ref":"संदर्भ","follow":"आरोग्य कर्मचारी संपर्क साधतील.","emer":"आणीबाणीत *112* वर कॉल करा"},
    }
    l = labels.get(lang, labels["en"])
    extra_line = f"\n📝 Note: {report.get('extra')}" if report.get("extra") else ""
    return (
        f"✅ *{l['title']}*\n\n"
        f"📋 *Summary:*\n"
        f"💊 {l['med']}: {report.get('medicine','—')}\n"
        f"🤒 {l['side']}: {report.get('sideEffect','—')}\n"
        f"📅 {l['when']}: {report.get('when','—')}\n"
        f"⚠️ {l['sev']}: {report.get('severity','—')}\n"
        f"🏥 {l['hosp']}: {report.get('hospital','—')}"
        f"{extra_line}\n\n"
        f"🔖 {l['ref']}: *{ref}*\n\n"
        f"_{l['follow']}_\n\n"
        f"🆘 {l['emer']}"
    )

def gen_ref():
    return "MED-" + hex(int(time.time()))[2:].upper()[-6:]

def get_session(phone):
    if phone not in sessions:
        sessions[phone] = {"step": "lang", "lang": "en", "report": {}}
    return sessions[phone]

def reset_session(phone):
    sessions[phone] = {"step": "lang", "lang": "en", "report": {}}

def pick_option(text, opts):
    text = text.strip()
    try:
        n = int(text)
        if 1 <= n <= len(opts):
            return opts[n - 1]
    except ValueError:
        pass
    for o in opts:
        if o.lower() == text.lower():
            return o
    return None

def send_whatsapp(to, message):
    """Send message via Gupshup outbound API."""
    payload = {
        "channel":  "whatsapp",
        "source":   GUPSHUP_SOURCE,
        "destination": to,
        "message":  json.dumps({"type": "text", "text": message}),
        "src.name": "MedSafe",
    }
    headers = {"apikey": GUPSHUP_API_KEY, "Content-Type": "application/x-www-form-urlencoded"}
    try:
        r = requests.post(GUPSHUP_URL, data=payload, headers=headers, timeout=10)
        print(f"Gupshup send → {r.status_code}: {r.text[:120]}")
    except Exception as e:
        print(f"Send error: {e}")

# ── Webhook endpoint ──
VERIFY_TOKEN = "medsafe_verify_123"

@app.route("/webhook", methods=["GET"])
def verify_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200
    return "Verification failed", 403

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.form.to_dict()
    if not data:
        data = request.get_json(force=True) or {}
   

# Gupshup wraps message in 'payload' JSON field
    try:
        payload = json.loads(data.get("payload", "{}"))
        phone = payload.get("sender", {}).get("phone", "")
        text = (payload.get("payload", {}).get("text") or "").strip()
    except Exception:
        phone = ""
        text = ""

    if not phone or not text:
        return jsonify({"status": "ignored"}), 200

    session = get_session(phone)
    lang    = session["lang"]
    L       = T[lang]
    reply   = ""

    # Reset triggers
    if text.lower() in ["hi", "hello", "start", "नमस्ते", "नमस्कार"]:
        reset_session(phone)
        send_whatsapp(phone, T["en"]["welcome"])
        return jsonify({"status": "ok"}), 200

    step = session["step"]

    if step == "lang":
        if text in ["1", "english", "English"]:
            session["lang"] = "en"; session["step"] = "medicine"
            reply = T["en"]["askMedicine"]
        elif text in ["2", "हिंदी"]:
            session["lang"] = "hi"; session["step"] = "medicine"
            reply = T["hi"]["askMedicine"]
        elif text in ["3", "मराठी"]:
            session["lang"] = "mr"; session["step"] = "medicine"
            reply = T["mr"]["askMedicine"]
        else:
            reply = T["en"]["welcome"]

    elif step == "medicine":
        session["report"]["medicine"] = text
        session["step"] = "sideEffect"
        reply = L["askSideEffect"]

    elif step == "sideEffect":
        session["report"]["sideEffect"] = text
        session["step"] = "when"
        reply = L["askWhen"]

    elif step == "when":
        picked = pick_option(text, L["when_opts"])
        if not picked:
            reply = L["invalid"]
        else:
            session["report"]["when"] = picked
            session["step"] = "severity"
            reply = L["askSeverity"]

    elif step == "severity":
        picked = pick_option(text, L["sev_opts"])
        if not picked:
            reply = L["invalid"]
        else:
            session["report"]["severity"] = picked
            session["step"] = "hospital"
            reply = L["askHospital"]

    elif step == "hospital":
        picked = pick_option(text, L["hosp_opts"])
        if not picked:
            reply = L["invalid"]
        else:
            session["report"]["hospital"] = picked
            session["step"] = "extra"
            reply = L["askExtra"]

    elif step == "extra":
        no_words = ["no", "नहीं", "नाही", "n", "na"]
        if text.lower() not in no_words:
            session["report"]["extra"] = text
        ref = gen_ref()
        # 👉 TODO: Save to your database here
        print(f"📋 New Report | Phone: {phone} | Ref: {ref} | Data: {session['report']}")
        reply = confirm_msg(lang, session["report"], ref) + "\n\n" + L["done"]
        reset_session(phone)

    else:
        reply = T["en"]["welcome"]
        reset_session(phone)

    if reply:
        send_whatsapp(phone, reply)

    return jsonify({"status": "ok"}), 200

@app.route("/", methods=["GET"])
def health():
    return "MedSafe Gupshup Bot is running ✅", 200

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"🚀 MedSafe Gupshup bot running on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
