import os
import io
import base64
from urllib.parse import quote
import requests
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from flask import Flask, render_template, request, jsonify, send_file

print("Starting CricGrid server...")

app = Flask(__name__, template_folder="templates", static_folder="static")

UPLOAD_DIR = os.path.join("static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

API_KEY = "b8223b60-c30c-4801-8261-13ee22f1f31c"
EXCEL_FILE = "playing_xi.xlsx"
DEFAULT_ICON = "https://cdn-icons-png.flaticon.com/512/166/166344.png"


def clean_role(role_text):
    r = (role_text or "").lower()
    if "bowl" in r:
        return "Bowler"
    if "all" in r:
        return "All-Rounder"
    if "keep" in r or "wk" in r:
        return "Wicketkeeper"
    return "Batter"


def make_chart_b64(fig):
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor="#081224")
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return "data:image/png;base64," + b64


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/api/matches")
def api_matches():
    url = f"https://api.cricapi.com/v1/currentMatches?apikey={API_KEY}&offset=0"
    try:
        res = requests.get(url, timeout=8).json()
        if res.get("status") == "success":
            return jsonify(res.get("data", []))
    except Exception as err:
        print("Matches error:", err)
    return jsonify([])


@app.route("/api/squad/<match_id>")
def api_squad(match_id):
    url = f"https://api.cricapi.com/v1/match_squad?apikey={API_KEY}&id={match_id}"
    players = []
    try:
        res = requests.get(url, timeout=8).json()
        if res.get("status") == "success":
            for team in res.get("data", []):
                tname = team.get("teamName", "Team")
                for p in team.get("players", []):
                    players.append({
                        "id": str(p.get("id")),
                        "name": p.get("name", "Player"),
                        "team": tname,
                        "role": clean_role(p.get("role")),
                        "country": "",
                        "battingStyle": "",
                        "bowlingStyle": "",
                        "runs": None,
                        "wickets": None,
                        "img": p.get("playerImg") or DEFAULT_ICON,
                        "custom": False
                    })
    except Exception as err:
        print("Squad error:", err)
    return jsonify(players)


@app.route("/api/player-info")
def api_player_info():
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({"found": False})
    q = quote(name)
    try:
        res = requests.get(f"https://api.cricapi.com/v1/players?apikey={API_KEY}&offset=0&search={q}", timeout=8).json()
        items = res.get("data") or []
        if res.get("status") == "success" and items:
            pick = next((it for it in items if (it.get("name") or "").lower() == name.lower()), items[0])
            detail = dict(pick)
            if pick.get("id"):
                info = requests.get(f"https://api.cricapi.com/v1/players_info?apikey={API_KEY}&id={pick['id']}", timeout=8).json()
                if (info.get("status") == "success" and isinstance(info.get("data"), dict)):
                    detail.update(info["data"])
            return jsonify({
                "found": True,
                "name": detail.get("name") or name,
                "role": clean_role(detail.get("role")),
                "country": detail.get("country") or "",
                "battingStyle": detail.get("battingStyle") or "",
                "bowlingStyle": detail.get("bowlingStyle") or "",
                "img": detail.get("playerImg") or DEFAULT_ICON
            })
    except Exception as err:
        print("Player lookup error:", err)
    return jsonify({"found": False})


@app.route("/api/upload-icon", methods=["POST"])
def api_upload_icon():
    file = request.files.get("icon")
    if not file or not file.filename:
        return jsonify({"error": "No file"}), 400
    clean_name = os.path.basename(file.filename)
    path = os.path.join(UPLOAD_DIR, clean_name)
    file.save(path)
    return jsonify({"url": f"/static/uploads/{clean_name}"})


@app.route("/api/player-graph", methods=["POST"])
def api_player_graph():
    p = (request.get_json() or {}).get("player", {})
    runs = int(p.get("runs") or 0)
    wkts = int(p.get("wickets") or 0)

    plt.style.use("dark_background")
    fig, ax = plt.subplots(figsize=(5.5, 3.2))
    fig.patch.set_facecolor("#081224")
    ax.set_facecolor("#0f203d")

    df = pd.DataFrame({"Metric": ["Runs", "Wickets"], "Value": [runs, wkts]})
    sns.barplot(data=df, x="Metric", y="Value", ax=ax, palette=["#38bdf8", "#818cf8"])
    ax.set_title(f"{p.get('name', 'Player')} ({p.get('team', '')}) - Stats", color="#e6f1ff")
    ax.set_xlabel("")
    ax.set_ylabel("Count", color="#b8d4f4")
    plt.tight_layout()

    return jsonify({"chart": make_chart_b64(fig)})


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    payload = request.get_json() or {}
    xi = payload.get("xi", [])
    match_type = (payload.get("match_type") or "MATCH").upper()
    metric = "wickets" if payload.get("metric") == "wickets" else "runs"

    if not xi:
        return jsonify({"error": "Pick at least 1 player first."}), 400

    df = pd.DataFrame([{
        "Name": p.get("name", ""),
        "Team": p.get("team", ""),
        "Country": p.get("country", ""),
        "Role": p.get("role", ""),
        "Batting": p.get("battingStyle", ""),
        "Bowling": p.get("bowlingStyle", ""),
        "Format": match_type,
        "Runs": int(p.get("runs") or 0),
        "Wickets": int(p.get("wickets") or 0)
    } for p in xi])

    df.to_excel(EXCEL_FILE, index=False)

    plt.style.use("dark_background")
    fig, ax = plt.subplots(figsize=(9, 4.2))
    fig.patch.set_facecolor("#081224")
    ax.set_facecolor("#0f203d")

    col = "Wickets" if metric == "wickets" else "Runs"
    sns.barplot(data=df, x="Name", y=col, ax=ax, color="#58a6ff")
    ax.set_title(f"{match_type} Playing XI ({len(xi)}/11) - {col}", color="#e6f1ff")
    ax.set_xlabel("")
    ax.set_ylabel(col, color="#b8d4f4")
    plt.xticks(rotation=25, ha="right", color="#e6f1ff")
    plt.yticks(color="#e6f1ff")
    plt.tight_layout()

    return jsonify({
        "message": f"Saved {len(xi)}/11 players to {EXCEL_FILE}",
        "chart": make_chart_b64(fig),
        "total_runs": int(df["Runs"].sum()),
        "total_wickets": int(df["Wickets"].sum())
    })


@app.route("/api/download")
def api_download():
    if os.path.exists(EXCEL_FILE):
        return send_file(EXCEL_FILE, as_attachment=True)
    return "No Excel file saved yet.", 404

def _build_extra_graph_b64(df, metric="runs", graph_type="bar"):
    plt.style.use("dark_background")
    fig, ax = plt.subplots(figsize=(9, 4.3))
    fig.patch.set_facecolor("#081224")
    ax.set_facecolor("#0f203d")

    is_wickets = (metric == "wickets")
    col = "Wickets" if is_wickets else "Runs"
    title_prefix = "Wickets (Bowling)" if is_wickets else "Runs (Batting)"

    if graph_type == "pie":
        vals = df[col].clip(lower=0)
        if vals.sum() == 0:
            vals = pd.Series([1] * len(df))
        pie_colors = ["#f59e0b", "#ef4444", "#a855f7", "#ec4899"] if is_wickets else ["#38bdf8", "#60a5fa", "#818cf8", "#22d3ee"]
        ax.pie(vals, labels=df["Name"], autopct="%1.0f%%", colors=pie_colors[:len(df)], textprops={"color": "#e6f1ff"})
        ax.set_title(f"{title_prefix} - Pie Share", color="#e6f1ff")
    elif graph_type == "barh":
        sns.barplot(data=df, x=col, y="Name", ax=ax, color="#fb7185" if is_wickets else "#38bdf8")
        ax.set_title(f"{title_prefix} - Horizontal Bar", color="#e6f1ff")
    elif graph_type == "line":
        sns.lineplot(data=df, x="Name", y=col, ax=ax, marker="o", linewidth=2.4, color="#f59e0b" if is_wickets else "#38bdf8")
        ax.set_title(f"{title_prefix} - Line Trend", color="#e6f1ff")
        plt.xticks(rotation=25, ha="right", color="#e6f1ff")
    elif graph_type == "scatter":
        sns.scatterplot(data=df, x="Runs", y="Wickets", hue="Role", s=130, ax=ax)
        ax.set_title("Runs vs Wickets - Scatter Comparison", color="#e6f1ff")
    elif graph_type == "box":
        sns.boxplot(data=df, x="Role", y=col, ax=ax, color="#c084fc" if is_wickets else "#60a5fa")
        ax.set_title(f"{title_prefix} by Role - Box Plot", color="#e6f1ff")
        plt.xticks(rotation=15, ha="right", color="#e6f1ff")
    else:
        if is_wickets:
            # Distinct visual style for wickets: warm amber/coral + stem/marker emphasis
            sns.barplot(data=df, x="Name", y="Wickets", ax=ax, color="#f97316", edgecolor="#fde68a", linewidth=1.2)
            ax.plot(range(len(df)), df["Wickets"], color="#fde047", marker="D", linewidth=1.5, linestyle="--", label="Wicket Pace")
            ax.legend(facecolor="#0b1628", edgecolor="#2b4c80")
            ax.set_title("Wickets Analysis - Distinct Bowling View", color="#fde68a")
        else:
            sns.barplot(data=df, x="Name", y="Runs", ax=ax, color="#38bdf8")
            ax.set_title("Runs Analysis - Bar View", color="#e6f1ff")
        plt.xticks(rotation=25, ha="right", color="#e6f1ff")

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor="#081224")
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return "data:image/png;base64," + b64


@app.route("/api/extra-graph", methods=["POST"])
def api_extra_graph():
    payload = request.get_json() or {}
    xi = payload.get("xi", [])
    metric = "wickets" if payload.get("metric") == "wickets" else "runs"
    graph_type = payload.get("graph_type", "bar")

    if not xi:
        return jsonify({"error": "Pick at least 1 player first."}), 400

    df = pd.DataFrame([{
        "Name": p.get("name", ""),
        "Team": p.get("team", ""),
        "Role": p.get("role", "Batter"),
        "Runs": int(p.get("runs") or 0),
        "Wickets": int(p.get("wickets") or 0)
    } for p in xi])

    return jsonify({
        "chart": _build_extra_graph_b64(df, metric=metric, graph_type=graph_type),
        "label": f"{metric.title()} ({graph_type})"
    })

if __name__ == "__main__":
    print("Open http://127.0.0.1:5000 in your browser.")
    app.run(host="127.0.0.1", port=5000, debug=False)