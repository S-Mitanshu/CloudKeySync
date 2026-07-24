"""
app.py  —  SBIBD Group Key Agreement Cloud File Share
======================================================
Participants register → TPA runs protocol → shared key
is derived → only key-holders can upload/download files.

Run locally : python app.py
Run on EC2  : gunicorn -w 2 -b 0.0.0.0:5000 app:app
"""

import os, json, hashlib, secrets, time
from flask import (Flask, request, redirect, url_for,
                   session, render_template, send_from_directory,
                   flash, jsonify)
from werkzeug.utils import secure_filename
from sbibd import setup
from protocol import TPA, Participant, P, G, pairing

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── In-memory "database" (persists while server is running) ──────────────
STATE = {
    "k"           : None,   # prime chosen by admin
    "v"           : None,   # k²+k+1
    "registrations": {},    # {name: participant_index}
    "keys_issued"  : {},    # {name: hex_session_key}
    "protocol_run" : False, # has TPA run the protocol yet?
    "E"            : None,
    "r1"           : None,
    "r2"           : None,
    "tpa"          : None,
    "parts"        : None,
    "conference_key": None, # hex string, same for all
    "files"        : [],    # [{name, uploader, size, time}]
}


def derive_session_token(participant_name: str, conference_key: str) -> str:
    """Each participant's login token = SHA256(name + conference_key)."""
    raw = (participant_name + conference_key).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


def is_authenticated():
    name = session.get("name")
    token = session.get("token")
    if not name or not token:
        return False
    conf_key = STATE.get("conference_key")
    if not conf_key:
        return False
    expected = derive_session_token(name, conf_key)
    return token == expected

def has_verified_conference_key():
    return session.get("verified_conference_key") == STATE.get("conference_key")
# ── Conference Key Verification ─────────────────────────────────────────
from flask import render_template_string

@app.route("/verify_key", methods=["GET", "POST"])
def verify_key():
    if not is_authenticated():
        flash("Please log in first.", "error")
        return redirect(url_for("login"))
    if request.method == "POST":
        entered_key = request.form.get("conference_key", "").strip()
        if entered_key == STATE.get("conference_key"):
            session["verified_conference_key"] = entered_key
            flash("Conference key verified. You may now upload/download files.", "ok")
            next_url = request.args.get("next") or url_for("dashboard")
            return redirect(next_url)
        else:
            flash("Incorrect conference key. Please try again.", "error")
    # Simple inline template for key entry
    return render_template_string('''
        {% extends "base.html" %}
        {% block title %}Verify Conference Key{% endblock %}
        {% block content %}
        <div class="card" style="max-width: 400px; margin: 40px auto;">
            <h2>🔑 Enter Conference Key</h2>
            <form method="POST">
                <div class="form-group">
                    <label for="conference_key">Conference Key (hex):</label>
                    <input type="text" id="conference_key" name="conference_key" required style="font-family: monospace;">
                </div>
                <button type="submit">Verify</button>
            </form>
        </div>
        {% endblock %}
    ''')


# ════════════════════════════════════════════════════════════════════
#  ROUTES
# ════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return render_template("index.html", state=STATE)


# ── Admin: configure group size ──────────────────────────────────────
@app.route("/admin/setup", methods=["POST"])
def admin_setup():
    k = int(request.form["k"])
    from sympy import isprime
    if not isprime(k):
        flash(f"k={k} is not prime. Use 2, 3, 5, 7, 11, 13 …", "error")
        return redirect(url_for("index"))
    STATE["k"] = k
    STATE["v"] = k*k + k + 1
    STATE["registrations"] = {}
    STATE["keys_issued"] = {}
    STATE["protocol_run"] = False
    STATE["conference_key"] = None
    STATE["files"] = []
    flash(f"Group configured: k={k}, max {STATE['v']} participants.", "ok")
    return redirect(url_for("index"))


# ── Participant: register ────────────────────────────────────────────
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", state=STATE)

    name = request.form["name"].strip()
    if not name:
        flash("Name cannot be empty.", "error")
        return redirect(url_for("register"))
    if STATE["k"] is None:
        flash("Admin has not configured the group yet.", "error")
        return redirect(url_for("register"))
    if STATE["protocol_run"]:
        flash("Protocol already run. Registration closed.", "error")
        return redirect(url_for("register"))
    if name in STATE["registrations"]:
        flash(f"'{name}' is already registered.", "error")
        return redirect(url_for("register"))
    if len(STATE["registrations"]) >= STATE["v"]:
        flash(f"Group full ({STATE['v']} participants max).", "error")
        return redirect(url_for("register"))

    idx = len(STATE["registrations"])
    STATE["registrations"][name] = idx
    flash(f"Registered as participant {idx}. Wait for admin to run the protocol.", "ok")
    return redirect(url_for("index"))


# ── Admin: run the key-agreement protocol ───────────────────────────
@app.route("/admin/run_protocol", methods=["POST"])
def run_protocol_route():
    if STATE["k"] is None:
        flash("Configure group first.", "error")
        return redirect(url_for("index"))
    if len(STATE["registrations"]) < 2:
        flash("Need at least 2 participants registered.", "error")
        return redirect(url_for("index"))

    k = STATE["k"]
    v = STATE["v"]

    # Use only as many SBIBD slots as we have registrants
    # (pad with dummy participants for the math; only real ones get keys)
    B, E, v_full, r1, r2 = setup(k)
    tpa = TPA(k)

    # Run protocol for all v slots
    parts = {i: Participant(i, tpa.issue_keys(i), E, r1, r2, tpa.g_fd)
             for i in range(v_full)}

    # Round 1
    msgs = {i: parts[i].round1_compute() for i in range(v_full)}
    for i in range(v_full):
        inbox = {j: msgs[j]["M"] for j in r1[i]}
        parts[i].store_r1_inbox(inbox)
        parts[i].round1_receive(inbox)

    # Round 2
    for i in range(v_full):
        inbox_C = {j: parts[j].C[i] for j in r2[i]}
        parts[i].round2_receive(inbox_C)

    # All participants share the same key — verify
    key_vals = [parts[i].K for i in range(v_full)]
    assert len(set(key_vals)) == 1, "Protocol failed: keys differ!"

    conference_key_hex = hex(key_vals[0])
    STATE["conference_key"] = conference_key_hex
    STATE["protocol_run"] = True
    STATE["E"] = E
    STATE["r1"] = r1
    STATE["r2"] = r2
    STATE["tpa"] = tpa
    STATE["parts"] = parts

    # Issue a session token to each registered participant
    for name in STATE["registrations"]:
        token = derive_session_token(name, conference_key_hex)
        STATE["keys_issued"][name] = token

    flash(f"Protocol complete! Conference key derived. "
          f"{len(STATE['registrations'])} participants can now log in.", "ok")
    return redirect(url_for("index"))


# ── Participant: login with their token ──────────────────────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html", state=STATE)

    name  = request.form["name"].strip()
    token = request.form["token"].strip()

    if not STATE["protocol_run"]:
        flash("Protocol not yet run. Check back later.", "error")
        return redirect(url_for("login"))

    expected = STATE["keys_issued"].get(name)
    if not expected or token != expected:
        flash("Invalid name or token. Access denied.", "error")
        return redirect(url_for("login"))

    session["name"]  = name
    session["token"] = token
    flash(f"Welcome, {name}! You are authenticated via the group key.", "ok")
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ── Participant dashboard ────────────────────────────────────────────
@app.route("/dashboard")
def dashboard():
    if not is_authenticated():
        flash("Please log in first.", "error")
        return redirect(url_for("login"))
    return render_template("dashboard.html",
                           name=session["name"],
                           state=STATE)


# ── Upload ───────────────────────────────────────────────────────────
@app.route("/upload", methods=["POST"])
def upload():

    if not is_authenticated():
        flash("Access denied: Invalid or expired group key.", "error")
        return redirect(url_for("login"))
    if not has_verified_conference_key():
        flash("Please enter the conference key to upload files.", "error")
        return redirect(url_for("verify_key", next=url_for("dashboard")))

    f = request.files.get("file")
    if not f or f.filename == "":
        flash("No file selected.", "error")
        return redirect(url_for("dashboard"))

    fname = secure_filename(f.filename)
    save_path = os.path.join(UPLOAD_FOLDER, fname)
    f.save(save_path)
    size = os.path.getsize(save_path)

    STATE["files"].append({
        "name"    : fname,
        "uploader": session["name"],
        "size"    : f"{size // 1024} KB" if size >= 1024 else f"{size} B",
        "time"    : time.strftime("%H:%M:%S"),
    })
    flash(f"'{fname}' uploaded successfully.", "ok")
    return redirect(url_for("dashboard"))


# ── Download ─────────────────────────────────────────────────────────
@app.route("/download/<filename>")
def download(filename):
    if not is_authenticated():
        flash("Access denied: Invalid or expired group key.", "error")
        return redirect(url_for("login"))
    if not has_verified_conference_key():
        flash("Please enter the conference key to download files.", "error")
        return redirect(url_for("verify_key", next=url_for("dashboard")))
    return send_from_directory(UPLOAD_FOLDER, secure_filename(filename),
                               as_attachment=True)


# ── API: status (useful for testing) ────────────────────────────────
@app.route("/api/status")
def api_status():
    return jsonify({
        "k"             : STATE["k"],
        "v"             : STATE["v"],
        "registered"    : len(STATE["registrations"]),
        "protocol_run"  : STATE["protocol_run"],
        "conference_key": STATE["conference_key"],
        "files"         : len(STATE["files"]),
    })


# ── Admin: token list view ──────────────────────────────────────
@app.route("/admin/token_list")
def admin_token_list():
    """Display all tokens in a printable format."""
    if not STATE["protocol_run"]:
        flash("Protocol not executed yet.", "error")
        return redirect(url_for("index"))
    
    return render_template("admin_tokens.html", state=STATE)


# ── Admin: reset system ──────────────────────────────────────────
@app.route("/admin/reset")
def admin_reset():
    """Reset all data."""
    STATE["k"] = None
    STATE["v"] = None
    STATE["registrations"] = {}
    STATE["keys_issued"] = {}
    STATE["protocol_run"] = False
    STATE["E"] = None
    STATE["r1"] = None
    STATE["r2"] = None
    STATE["tpa"] = None
    STATE["parts"] = None
    STATE["conference_key"] = None
    STATE["files"] = []
    flash("System reset. Ready for new configuration.", "ok")
    return redirect(url_for("index"))


# ── Admin Panel ──────────────────────────────────────────────────
@app.route("/admin")
def admin_panel():
    """Admin dashboard."""
    return render_template("admin.html", state=STATE)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
