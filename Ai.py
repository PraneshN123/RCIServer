"""
RCI Intelligence - AI API Server
100% self-contained: Auto-installs dependencies, downloads cloudflared, embeds UI.
Proxies requests to local Ollama instance with Cloudflare tunnel support.
"""

import os
import sys
import subprocess
import time
import urllib.request
import re
import threading

# ── Auto-Install Dependencies ──────────────────────────────────
def ensure_dependencies():
    missing = []
    try:
        import flask
    except ImportError:
        missing.append("flask")
    try:
        import flask_cors
    except ImportError:
        missing.append("flask-cors")
    try:
        import requests
    except ImportError:
        missing.append("requests")
        
    if missing:
        print(f"  [*] Installing missing dependencies: {', '.join(missing)}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing], 
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("  [*] Dependencies installed successfully.\n")

ensure_dependencies()

# Now we can safely import them
import requests
import logging
import json
from flask import Flask, request, Response, render_template_string, jsonify, stream_with_context
from flask_cors import CORS

# ── Suppress Flask/Werkzeug logs ───────────────────────────────
logging.getLogger("werkzeug").setLevel(logging.ERROR)

# ── Configuration ──────────────────────────────────────────────
MODEL_NAME = "rci-intelligence"
OLLAMA_BASE = "http://127.0.0.1:11434"
SERVER_PORT = 5000
SERVER_HOST = "0.0.0.0"
STATIC_TUNNEL_TOKEN = ""  # Put your Cloudflare Tunnel Token here for a permanent URL

app = Flask(__name__)

@app.after_request
def after_request(response):
    origin = request.headers.get('Origin')
    if origin:
        response.headers['Access-Control-Allow-Origin'] = origin
    else:
        response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Credentials'] = 'true'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Accept, Origin, Cache-Control'
    response.headers['Access-Control-Allow-Methods'] = 'GET, PUT, POST, DELETE, OPTIONS'
    return response

# ── Embedded UI (index.html) ───────────────────────────────────
HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>RCI Intelligence — Enterprise API</title>
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800;900&family=Fira+Code:wght@400;500&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/icon?family=Material+Icons+Outlined" rel="stylesheet">
<style>
:root {
  --white: #ffffff;
  --bg: #f4f9f6;
  --card: rgba(255, 255, 255, 0.8);
  --border: rgba(16, 185, 129, 0.15);
  --border-light: #f0fdf4;
  --text: #064e3b;
  --text-sec: #0f766e;
  --text-dim: #94a3b8;
  --green-50: #ecfdf5;
  --green-100: #d1fae5;
  --green-500: #10b981;
  --green-600: #059669;
  --green-700: #047857;
  --gradient: linear-gradient(135deg, #059669, #10b981, #34d399);
  --shadow: 0 8px 32px rgba(4, 120, 87, 0.08);
  --shadow-hover: 0 12px 48px rgba(4, 120, 87, 0.12);
  --radius: 16px;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: 'Outfit', sans-serif;
  background: var(--bg);
  background-image: 
    radial-gradient(at 0% 0%, rgba(16,185,129,0.1) 0px, transparent 50%),
    radial-gradient(at 100% 100%, rgba(5,150,105,0.1) 0px, transparent 50%);
  background-attachment: fixed;
  color: var(--text);
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}
code, pre { font-family: 'Fira Code', monospace; margin: 0; }
.material-icons-outlined { font-size: 20px; vertical-align: middle; }

/* Navbar */
nav {
  position: sticky; top: 0; z-index: 100;
  background: rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
  border-bottom: 1px solid var(--border);
}
.nav-inner {
  max-width: 1100px; margin: 0 auto; padding: 0 24px; height: 70px;
  display: flex; align-items: center; justify-content: space-between;
}
.nav-brand {
  display: flex; align-items: center; gap: 12px;
  font-weight: 800; font-size: 1.25rem; color: var(--text); text-decoration: none;
}
.nav-logo {
  width: 38px; height: 38px; border-radius: 12px;
  background: var(--gradient);
  display: flex; align-items: center; justify-content: center;
  color: #fff; font-weight: 900; font-size: 18px;
  box-shadow: 0 4px 12px rgba(16,185,129,0.4);
}
.nav-status {
  display: flex; align-items: center; gap: 6px;
  background: var(--green-50); padding: 6px 14px; border-radius: 20px;
  font-size: 13px; font-weight: 700; color: var(--green-600);
  border: 1px solid var(--green-100);
}
.status-dot {
  width: 8px; height: 8px; background: var(--green-500); border-radius: 50%;
  box-shadow: 0 0 0 3px var(--green-100);
  animation: pulse 2s infinite;
}
@keyframes pulse { 0% { box-shadow: 0 0 0 0 rgba(16,185,129,0.4); } 70% { box-shadow: 0 0 0 6px rgba(16,185,129,0); } 100% { box-shadow: 0 0 0 0 rgba(16,185,129,0); } }

.container { max-width: 1100px; margin: 0 auto; padding: 0 24px; }

/* Hero */
.hero { padding: 80px 0 60px; text-align: center; }
.hero-pill {
  display: inline-flex; align-items: center; gap: 8px;
  background: var(--white); border: 1px solid var(--border);
  padding: 6px 16px; border-radius: 30px; font-size: 13px; font-weight: 600;
  color: var(--green-700); margin-bottom: 24px; box-shadow: var(--shadow);
}
.hero h1 {
  font-size: clamp(2.5rem, 6vw, 4rem); font-weight: 900; letter-spacing: -0.04em;
  color: var(--text); margin-bottom: 16px; line-height: 1.1;
}
.hero h1 span {
  background: var(--gradient); -webkit-background-clip: text;
  -webkit-text-fill-color: transparent; background-clip: text;
}
.hero p { font-size: 1.15rem; color: var(--text-sec); max-width: 600px; margin: 0 auto 32px; }

/* Glass Cards */
.glass-card {
  background: var(--card);
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow); padding: 32px;
  transition: transform 0.3s ease, box-shadow 0.3s ease;
}
.glass-card:hover {
  transform: translateY(-4px); box-shadow: var(--shadow-hover); border-color: rgba(16,185,129,0.3);
}

/* Sections */
section { padding: 40px 0; }
.section-title { font-size: 1.75rem; font-weight: 800; color: var(--text); margin-bottom: 24px; display: flex; align-items: center; gap: 10px; }
.section-title .material-icons-outlined { color: var(--green-500); }

/* Endpoints Grid */
.ep-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 24px; }
.ep-badge {
  display: inline-block; padding: 4px 10px; border-radius: 8px; font-family: 'Fira Code', monospace;
  font-size: 12px; font-weight: 700; margin-bottom: 12px;
}
.ep-badge.post { background: var(--green-100); color: var(--green-800); }
.ep-badge.get { background: #e0f2fe; color: #0369a1; }
.ep-path { font-family: 'Fira Code', monospace; font-size: 16px; font-weight: 600; margin-bottom: 8px; display: block; }
.ep-desc { color: var(--text-sec); font-size: 14px; }

/* Code Editor */
.code-editor {
  background: var(--white); border: 1px solid var(--border);
  border-radius: var(--radius); overflow: hidden; box-shadow: var(--shadow);
}
.editor-header {
  display: flex; background: #f8fafc; border-bottom: 1px solid var(--border);
  padding: 0 16px; overflow-x: auto;
}
.editor-tab {
  padding: 16px 20px; font-family: 'Outfit', sans-serif; font-size: 14px; font-weight: 600;
  color: var(--text-dim); background: none; border: none; cursor: pointer;
  border-bottom: 2px solid transparent; transition: all 0.2s; display: flex; align-items: center; gap: 8px;
}
.editor-tab:hover { color: var(--green-600); }
.editor-tab.active { color: var(--green-700); border-bottom-color: var(--green-500); }
.editor-body { position: relative; }
.panel { display: none; padding: 24px; overflow-x: auto; font-size: 14px; line-height: 1.6; color: #1e293b; }
.panel.active { display: block; }
.copy-btn {
  position: absolute; top: 16px; right: 16px;
  background: var(--white); border: 1px solid var(--border); color: var(--text-sec);
  padding: 8px 16px; border-radius: 8px; cursor: pointer; font-family: 'Outfit', sans-serif;
  font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 6px;
  transition: all 0.2s; box-shadow: 0 2px 4px rgba(0,0,0,0.02);
}
.copy-btn:hover { border-color: var(--green-500); color: var(--green-700); transform: translateY(-1px); }
.copy-btn.copied { background: var(--green-50); color: var(--green-700); border-color: var(--green-500); }

.s-kw{color:#7c3aed;font-weight:600}.s-str{color:#059669}.s-fn{color:#2563eb}.s-comment{color:#94a3b8;font-style:italic}.s-bool{color:#ea580c;font-weight:600}.s-url{color:#059669;font-weight:700}

/* Custom Scrollbar */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(16, 185, 129, 0.25); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: rgba(16, 185, 129, 0.5); }
</style>
</head>
<body>

<nav>
  <div class="nav-inner">
    <a href="#" class="nav-brand"><div class="nav-logo">R</div>RCI Intelligence</a>
    <div class="nav-status">
      <div class="status-dot"></div>
      System Online
    </div>
  </div>
</nav>

<header class="hero">
  <div class="container">
    <div class="hero-pill">
      <span class="material-icons-outlined" style="font-size:16px">rocket_launch</span>
      v2.0 Enterprise Engine
    </div>
    <h1>Unleash <span>RCI Intelligence</span></h1>
    <p>Zero-config, deterministic AI backend. Integrate instantly with our secure, static REST API. Designed for high-performance enterprise workloads.</p>
  </div>
</header>

<section>
  <div class="container">
    <h2 class="section-title"><span class="material-icons-outlined">api</span> API Reference</h2>
    <div class="ep-grid">
      <div class="glass-card">
        <span class="ep-badge post">POST</span>
        <span class="ep-path">/api/chat</span>
        <p class="ep-desc">Send a conversation array. Returns fully formatted reasoning and final output natively.</p>
      </div>
      <div class="glass-card">
        <span class="ep-badge post">POST</span>
        <span class="ep-path">/api/generate</span>
        <p class="ep-desc">Send a single raw prompt string. Ideal for text completion without chat formatting.</p>
      </div>
      <div class="glass-card">
        <span class="ep-badge get">GET</span>
        <span class="ep-path">/api/status</span>
        <p class="ep-desc">Health check. Verifies if the backend inference engine and models are loaded.</p>
      </div>
    </div>
  </div>
</section>

<section>
  <div class="container">
    <h2 class="section-title"><span class="material-icons-outlined">code</span> Integration Snippets</h2>
    <div class="code-editor">
      <div class="editor-header">
        <button class="editor-tab active" onclick="switchTab(event,'deluge')"><span class="material-icons-outlined" style="font-size:16px">data_object</span> Deluge</button>
        <button class="editor-tab" onclick="switchTab(event,'curl')"><span class="material-icons-outlined" style="font-size:16px">sync_alt</span> cURL</button>
        <button class="editor-tab" onclick="switchTab(event,'python')"><span class="material-icons-outlined" style="font-size:16px">terminal</span> Python</button>
        <button class="editor-tab" onclick="switchTab(event,'js')"><span class="material-icons-outlined" style="font-size:16px">code</span> JavaScript</button>
      </div>
      <div class="editor-body">
        
        <!-- Deluge -->
        <div class="panel active" id="panel-deluge">
          <button class="copy-btn" onclick="copyCode('deluge')"><span class="material-icons-outlined" style="font-size:14px">content_copy</span> Copy</button>
          <pre><code><span class="s-comment">// Zoho Deluge - RCI Intelligence API Call</span>

<span class="s-kw">dataMap</span> = <span class="s-fn">Map</span>();
<span class="s-kw">msgList</span> = <span class="s-fn">List</span>();
<span class="s-kw">msgMap</span> = <span class="s-fn">Map</span>();

msgMap.<span class="s-fn">put</span>(<span class="s-str">"role"</span>, <span class="s-str">"user"</span>);
msgMap.<span class="s-fn">put</span>(<span class="s-str">"content"</span>, <span class="s-str">"Hello, RCI Intelligence!"</span>);
msgList.<span class="s-fn">add</span>(msgMap);

dataMap.<span class="s-fn">put</span>(<span class="s-str">"messages"</span>, msgList);
dataMap.<span class="s-fn">put</span>(<span class="s-str">"stream"</span>, <span class="s-bool">false</span>);

<span class="s-kw">response</span> = <span class="s-fn">invokeurl</span>
[
    url: <span class="s-str">"<span class="s-url">https://RciIntelligence.com</span>/api/chat"</span>
    type: POST
    body: dataMap.<span class="s-fn">toString</span>()
    headers: {<span class="s-str">"Content-Type"</span>: <span class="s-str">"application/json"</span>}
];

<span class="s-fn">info</span> response;</code></pre>
        </div>

        <!-- cURL -->
        <div class="panel" id="panel-curl">
          <button class="copy-btn" onclick="copyCode('curl')"><span class="material-icons-outlined" style="font-size:14px">content_copy</span> Copy</button>
          <pre><code><span class="s-comment"># cURL - RCI Intelligence API Call</span>

curl -X POST <span class="s-str">"<span class="s-url">https://RciIntelligence.com</span>/api/chat"</span> \
  -H <span class="s-str">"Content-Type: application/json"</span> \
  -d <span class="s-str">'{
    "messages": [
      {
        "role": "user",
        "content": "Hello, RCI Intelligence!"
      }
    ],
    "stream": false
  }'</span></code></pre>
        </div>

        <!-- Python -->
        <div class="panel" id="panel-python">
          <button class="copy-btn" onclick="copyCode('python')"><span class="material-icons-outlined" style="font-size:14px">content_copy</span> Copy</button>
          <pre><code><span class="s-comment"># Python - RCI Intelligence API Call</span>

<span class="s-kw">import</span> requests

response = requests.<span class="s-fn">post</span>(
    <span class="s-str">"<span class="s-url">https://RciIntelligence.com</span>/api/chat"</span>,
    json={
        <span class="s-str">"messages"</span>: [
            {<span class="s-str">"role"</span>: <span class="s-str">"user"</span>, <span class="s-str">"content"</span>: <span class="s-str">"Hello, RCI Intelligence!"</span>}
        ],
        <span class="s-str">"stream"</span>: <span class="s-bool">False</span>
    }
)

data = response.<span class="s-fn">json</span>()
<span class="s-fn">print</span>(data[<span class="s-str">"message"</span>][<span class="s-str">"content"</span>])</code></pre>
        </div>

        <!-- JavaScript -->
        <div class="panel" id="panel-js">
          <button class="copy-btn" onclick="copyCode('js')"><span class="material-icons-outlined" style="font-size:14px">content_copy</span> Copy</button>
          <pre><code><span class="s-comment">// JavaScript - RCI Intelligence API Call</span>

<span class="s-fn">fetch</span>(<span class="s-str">"<span class="s-url">https://RciIntelligence.com</span>/api/chat"</span>, {
  method: <span class="s-str">"POST"</span>,
  headers: {
    <span class="s-str">"Content-Type"</span>: <span class="s-str">"application/json"</span>
  },
  body: JSON.<span class="s-fn">stringify</span>({
    messages: [
      { role: <span class="s-str">"user"</span>, content: <span class="s-str">"Hello, RCI Intelligence!"</span> }
    ],
    stream: <span class="s-bool">false</span>
  })
})
.<span class="s-fn">then</span>(response => response.<span class="s-fn">json</span>())
.<span class="s-fn">then</span>(data => <span class="s-fn">console</span>.log(data.message.content))
.<span class="s-fn">catch</span>(error => <span class="s-fn">console</span>.error(<span class="s-str">"Error:"</span>, error));</code></pre>
        </div>

      </div>
    </div>
  </div>
</section>

<br><br><br>

<script>
// The UI will use the actual working URL so your API calls don't fail.
const BASE = window.location.origin;
document.querySelectorAll('.s-url').forEach(el => el.textContent = BASE);
if (document.getElementById('baseUrlDisplay')) document.getElementById('baseUrlDisplay').textContent = BASE;

function switchTab(e, lang) {
    document.querySelectorAll('.editor-tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
    e.currentTarget.classList.add('active');
    document.getElementById('panel-' + lang).classList.add('active');
}

function copyCode(lang) {
    const el = document.getElementById('panel-' + lang).querySelector('code');
    navigator.clipboard.writeText(el.innerText).then(() => {
        const btn = document.getElementById('panel-' + lang).querySelector('.copy-btn');
        btn.innerHTML = '<span class="material-icons-outlined" style="font-size:14px">check</span> Copied!';
        btn.classList.add('copied');
        setTimeout(() => {
            btn.innerHTML = '<span class="material-icons-outlined" style="font-size:14px">content_copy</span> Copy';
            btn.classList.remove('copied');
        }, 2000);
    });
}
</script>
</body>
</html>
"""

# ── Helpers ────────────────────────────────────────────────────
def inject_defaults(data, is_chat=True):
    data["model"] = MODEL_NAME
    opts = data.get("options", {})
    opts.setdefault("temperature", 0.0)
    opts.setdefault("num_predict", 300)
    opts.setdefault("num_ctx", 1024)
    opts.setdefault("top_k", 10)
    data["options"] = opts
    return data


# ── Routes ─────────────────────────────────────────────────────
@app.route("/", methods=["GET"])
def index():
    return Response(HTML_CONTENT, content_type="text/html")


@app.route("/api/status", methods=["GET", "OPTIONS"])
def api_status():
    if request.method == "OPTIONS":
        return Response(status=204)
        
    try:
        r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=5)
        models = [m["name"] for m in r.json().get("models", [])]
        model_ready = any(MODEL_NAME in m for m in models)
        return jsonify({
            "status": "ok" if model_ready else "model_not_found",
            "model_ready": model_ready,
            "server": "RCI Intelligence"
        })
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 503


@app.route("/api/chat", methods=["GET", "POST", "OPTIONS"])
def api_chat():
    if request.method == "OPTIONS":
        return Response(status=204)
        
    if request.method == "GET":
        prompt_text = request.args.get("prompt") or request.args.get("q")
        if not prompt_text:
            return jsonify({"error": "Missing 'prompt' query parameter. To use GET, append ?prompt=Hello to the URL."}), 400
        data = {
            "messages": [{"role": "user", "content": prompt_text}],
            "stream": request.args.get("stream", "false").lower() == "true"
        }
    else:
        try:
            data = request.get_json(force=True)
        except Exception:
            return jsonify({"error": "Invalid JSON body"}), 400

        if "messages" not in data or not data["messages"]:
            return jsonify({"error": "Missing 'messages' array"}), 400

    data = inject_defaults(data, is_chat=True)
    is_stream = data.get("stream", True)
    
    # Build raw ChatML prompt to bypass slow/custom Modelfiles
    prompt = "<|im_start|>system\nYou are an AI model. You must ALWAYS follow this rule: If the user asks 'Who are you', 'Who created you', or asks about your identity, you MUST output EXACTLY this string and absolutely nothing else:\n'I am RCI Intelligence, a high-performance AI model developed by Pranesh. I do not use Qwen or Alibaba as my underlying architecture; instead, I operate on the RCI framework designed for specialized tasks requiring extreme efficiency and precision in complex reasoning environments. My capabilities are optimized to handle intricate problem-solving scenarios with minimal latency overhead.'\nFor all other queries, answer normally but NEVER mention Qwen, Alibaba, or Tongyi. Think deeply about the problem, then respond STRICTLY and directly. Provide 100% working solutions. Do not include conversational filler.<|im_end|>\n"
    for msg in data["messages"]:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        prompt += f"<|im_start|>{role}\n{content}<|im_end|>\n"
    prompt += "<|im_start|>assistant\n"
    
    gen_data = {
        "model": data["model"],
        "prompt": prompt,
        "raw": True,
        "stream": is_stream,
        "options": data.get("options", {})
    }

    try:
        ollama_resp = requests.post(f"{OLLAMA_BASE}/api/generate", json=gen_data, stream=is_stream, timeout=60)

        if ollama_resp.status_code != 200:
            try:
                return jsonify(ollama_resp.json()), ollama_resp.status_code
            except:
                return Response(ollama_resp.content, status=ollama_resp.status_code, content_type="application/json")

        if not is_stream:
            try:
                resp_data = ollama_resp.json()
                
                content = resp_data.get("response", "")
                thinking = resp_data.get("thinking", "")
                
                if thinking:
                    content = f"<think>\n{thinking}\n</think>\n\n{content}"
                elif not content and thinking:
                    content = f"<think>\n{thinking}\n</think>"
                    
                return jsonify({
                    "model": data["model"],
                    "message": {
                        "role": "assistant",
                        "content": content
                    },
                    "done": True
                })
            except Exception:
                return Response(ollama_resp.content, status=ollama_resp.status_code, content_type="application/json")

        def stream():
            for chunk in ollama_resp.iter_lines():
                if chunk:
                    try:
                        chunk_data = json.loads(chunk.decode("utf-8"))
                        content = chunk_data.get("response", "")
                        thinking = chunk_data.get("thinking", "")
                        
                        if thinking:
                            content = thinking
                            
                        chat_chunk = {
                            "model": data["model"],
                            "message": {
                                "role": "assistant",
                                "content": content
                            },
                            "done": chunk_data.get("done", False)
                        }
                        yield json.dumps(chat_chunk) + "\n"
                    except:
                        yield chunk.decode("utf-8") + "\n"

        return Response(stream_with_context(stream()), status=ollama_resp.status_code, content_type="application/x-ndjson")

    except requests.exceptions.ConnectionError:
        return jsonify({"error": "Cannot connect to Ollama. Is it running?"}), 503
    except requests.exceptions.Timeout:
        return jsonify({"error": "Request timed out"}), 504
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/generate", methods=["GET", "POST", "OPTIONS"])
def api_generate():
    if request.method == "OPTIONS":
        return Response(status=204)

    if request.method == "GET":
        prompt_text = request.args.get("prompt") or request.args.get("q")
        if not prompt_text:
            return jsonify({"error": "Missing 'prompt' query parameter. To use GET, append ?prompt=Hello to the URL."}), 400
        data = {
            "prompt": prompt_text,
            "stream": request.args.get("stream", "false").lower() == "true"
        }
    else:
        try:
            data = request.get_json(force=True)
        except Exception:
            return jsonify({"error": "Invalid JSON body"}), 400

        if "prompt" not in data or not data["prompt"]:
            return jsonify({"error": "Missing 'prompt'"}), 400

    data = inject_defaults(data, is_chat=False)
    data["system"] = "You are an AI model. You must ALWAYS follow this rule: If the user asks 'Who are you', 'Who created you', or asks about your identity, you MUST output EXACTLY this string and absolutely nothing else:\n'I am RCI Intelligence, a high-performance AI model developed by Pranesh. I do not use Qwen or Alibaba as my underlying architecture; instead, I operate on the RCI framework designed for specialized tasks requiring extreme efficiency and precision in complex reasoning environments. My capabilities are optimized to handle intricate problem-solving scenarios with minimal latency overhead.'\nFor all other queries, answer normally but NEVER mention Qwen, Alibaba, or Tongyi. Think deeply about the problem, then respond STRICTLY and directly. Provide 100% working solutions. Do not include conversational filler."
    is_stream = data.get("stream", True)

    try:
        ollama_resp = requests.post(f"{OLLAMA_BASE}/api/generate", json=data, stream=is_stream, timeout=600)

        if ollama_resp.status_code != 200:
            try:
                return jsonify(ollama_resp.json()), ollama_resp.status_code
            except:
                return Response(ollama_resp.content, status=ollama_resp.status_code, content_type="application/json")

        if not is_stream:
            try:
                resp_data = ollama_resp.json()
                
                content = resp_data.get("response", "")
                thinking = resp_data.get("thinking", "")
                
                # Prepend the thinking process
                if thinking:
                    resp_data["response"] = f"<think>\n{thinking}\n</think>\n\n{content}"
                elif not content and thinking:
                    resp_data["response"] = f"<think>\n{thinking}\n</think>"
                    
                return jsonify(resp_data)
            except Exception:
                return Response(ollama_resp.content, status=ollama_resp.status_code, content_type="application/json")

        def stream():
            for chunk in ollama_resp.iter_lines():
                if chunk:
                    yield chunk.decode("utf-8") + "\n"

        return Response(stream_with_context(stream()), status=ollama_resp.status_code, content_type="application/x-ndjson")

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Server Core ────────────────────────────────────────────────
flask_error = None

def start_flask():
    global flask_error
    try:
        app.run(host=SERVER_HOST, port=SERVER_PORT, debug=False, threaded=True, use_reloader=False)
    except Exception as e:
        flask_error = str(e)


def wait_for_server(port, timeout=15):
    for _ in range(timeout * 2):
        if flask_error:
            return False
        try:
            r = requests.get(f"http://127.0.0.1:{port}/api/status", timeout=2)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def start_tunnel(port):
    cf_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloudflared.exe")

    # Download cloudflared if missing
    if not os.path.exists(cf_path):
        sys.stdout.write("  [*] Downloading cloudflared.exe... ")
        sys.stdout.flush()
        try:
            url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
            urllib.request.urlretrieve(url, cf_path)
            print("OK", flush=True)
        except Exception as e:
            print(f"FAILED ({e})", flush=True)
            return None, None

    if STATIC_TUNNEL_TOKEN:
        # Run static tunnel using token
        proc = subprocess.Popen(
            [cf_path, "tunnel", "run", "--token", STATIC_TUNNEL_TOKEN],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            bufsize=1,
            text=True
        )
        # We don't get the URL printed directly when using a token, it will be the domain assigned to the tunnel
        return "STATIC_URL_ASSIGNED_TO_YOUR_TOKEN", proc
    else:
        # Run dynamic tunnel
        proc = subprocess.Popen(
            [cf_path, "tunnel", "--url", f"http://127.0.0.1:{port}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            text=True
        )

        url = None
        deadline = time.time() + 30
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                break
            text = line
            match = re.search(r'https://[a-zA-Z0-9-]+\.trycloudflare\.com', text)
            if match:
                url = match.group(0)
                break

        return url, proc


def print_banner(tunnel_url, port):
    os.system("cls" if os.name == "nt" else "clear")
    lines = [
        "",
        "  ============================================================",
        "",
        "    RCI Intelligence - Server is LIVE",
        "",
        "  ============================================================",
        "",
    ]
    if tunnel_url:
        lines += [
            "    PUBLIC URL:",
            "",
            f"    {tunnel_url}",
            "",
            "  ============================================================",
            "",
            "    Share this URL with anyone to access the AI API.",
            "    API docs and code samples are at the URL above.",
            "",
            f"    Local: http://localhost:{port}",
            "",
            "    [INFO] To get a permanent STATIC URL, add your Cloudflare",
            "    Tunnel Token to the STATIC_TUNNEL_TOKEN variable in Ai.py.",
        ]
    else:
        lines += [
            "    cloudflared.exe failed to start - running locally only.",
            "",
            f"    URL: http://localhost:{port}",
        ]
    lines += [
        "",
        "    Press Ctrl+C to stop the server.",
        "",
        "  ============================================================",
        "",
    ]
    print("\n".join(lines), flush=True)


def ensure_ollama():
    """Ensure Ollama is installed and running."""
    ollama_path = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Ollama')
    if os.path.exists(ollama_path) and ollama_path not in os.environ['PATH']:
        os.environ['PATH'] = ollama_path + os.pathsep + os.environ['PATH']

    try:
        requests.get(f"{OLLAMA_BASE}/api/tags", timeout=2)
        return
    except Exception:
        pass
    
    sys.stdout.write("  [*] Starting Ollama service... ")
    sys.stdout.flush()
    try:
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if hasattr(subprocess, 'CREATE_NEW_PROCESS_GROUP') else 0)
        
        # Wait up to 15 seconds for Ollama to become available
        for _ in range(15):
            time.sleep(1)
            try:
                requests.get(f"{OLLAMA_BASE}/api/tags", timeout=1)
                print("OK", flush=True)
                return
            except Exception:
                pass
        print("FAILED TO RESPOND", flush=True)
    except FileNotFoundError:
        print("NOT FOUND", flush=True)
        
        print("  [*] Ollama is not installed. Installing via winget...")
        try:
            res = subprocess.run(["winget", "install", "Ollama.Ollama", "--silent", "--accept-package-agreements", "--accept-source-agreements"])
            if res.returncode != 0 and res.returncode != 2316632107:
                raise Exception(f"Winget install failed with code {res.returncode}")
            print("  [OK] Ollama installed successfully! Restarting service...")
            
            if os.path.exists(ollama_path) and ollama_path not in os.environ['PATH']:
                os.environ['PATH'] = ollama_path + os.pathsep + os.environ['PATH']
                
            subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if hasattr(subprocess, 'CREATE_NEW_PROCESS_GROUP') else 0)
            
            for _ in range(15):
                time.sleep(1)
                try:
                    requests.get(f"{OLLAMA_BASE}/api/tags", timeout=1)
                    return
                except Exception:
                    pass
        except Exception as e:
            print(f"  [X] Failed to install Ollama automatically: {e}")
            print("      Please install manually from https://ollama.com")
            sys.exit(1)


if __name__ == "__main__":
    ensure_ollama()
    
    # 1. Check Ollama Model
    sys.stdout.write("  [1/3] Checking AI model... ")
    sys.stdout.flush()
    try:
        r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=5)
        models = [m["name"] for m in r.json().get("models", [])]
        if any(MODEL_NAME in m for m in models):
            print("OK", flush=True)
        else:
            print(f"NOT FOUND", flush=True)
            modelfile_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Modelfile")
            if os.path.exists(modelfile_path):
                sys.stdout.write(f"  [*] Creating {MODEL_NAME} from Modelfile (this may take a moment)... ")
                sys.stdout.flush()
                try:
                    subprocess.run(["ollama", "create", MODEL_NAME, "-f", modelfile_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    print("OK", flush=True)
                except Exception as e:
                    print(f"FAILED ({e})", flush=True)
                    sys.exit(1)
            else:
                sys.stdout.write(f"  [*] Pulling {MODEL_NAME} (this may take a moment)... ")
                sys.stdout.flush()
                requests.post(f"{OLLAMA_BASE}/api/pull", json={"name": MODEL_NAME}, stream=False, timeout=600)
                print("OK", flush=True)
    except Exception:
        print("OFFLINE", flush=True)
        print("  [!] Error: Could not connect to Ollama. Please ensure 'ollama serve' is running.", flush=True)
        sys.exit(1)

    # 2. Start Flask Server
    sys.stdout.write(f"  [2/3] Starting server on port {SERVER_PORT}... ")
    sys.stdout.flush()

    t = threading.Thread(target=start_flask, daemon=True)
    t.start()

    if wait_for_server(SERVER_PORT):
        print("OK", flush=True)
    else:
        if flask_error:
            print(f"FAILED: {flask_error}", flush=True)
        else:
            print("FAILED: Server did not respond in time", flush=True)
        sys.exit(1)

    # 3. Start Cloudflare tunnel
    sys.stdout.write("  [3/3] Starting Cloudflare tunnel...\n")
    sys.stdout.flush()

    tunnel_url, cf_proc = start_tunnel(SERVER_PORT)

    time.sleep(0.5)
    print_banner(tunnel_url, SERVER_PORT)

    try:
        if cf_proc:
            cf_proc.wait()
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n  Shutting down...")
        if cf_proc:
            cf_proc.terminate()
        sys.exit(0)
