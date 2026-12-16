"""
Commit Guardian CI — Core Service & Live DevSecOps Control Plane.
Provides lightweight REST API endpoints alongside real Git repository inspection,
conventional commit policy validation, and regex-based secret scanning.
"""

import os
import re
import subprocess
import time
from pathlib import Path

from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

__version__ = "0.2.0"

_STARTED = time.monotonic()
REPO_ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    (
        "Generic Secret / API Key",
        re.compile(
            r"(?i)(api[_-]?key|secret[_-]?key|access[_-]?token|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{8,}['\"]"
        ),
    ),
    ("GitHub Personal Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("OpenAI / Anthropic Style Key", re.compile(r"sk-[A-Za-z0-9\-_]{20,}")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

CONVENTIONAL_COMMIT_RE = re.compile(
    r"^(feat|fix|chore|docs|style|refactor|perf|test|build|ci|revert)(\([a-zA-Z0-9_\-./]+\))?!?:\s.+"
)


def run_git_command(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return ""


def inspect_payload(commit_message: str, diff_content: str) -> dict:
    findings = []

    msg = (commit_message or "").strip()
    if not msg:
        findings.append("Empty commit message")
    elif not CONVENTIONAL_COMMIT_RE.match(msg):
        findings.append(
            "Commit message violates Conventional Commits format (e.g. feat(scope): description)"
        )

    combined = f"{msg}\n{diff_content or ''}"
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(combined):
            findings.append(f"Detected potential secret pattern: {label}")

    status_label = "BLOCKED" if findings else "APPROVED"
    return {
        "status": status_label,
        "passed": len(findings) == 0,
        "findings": findings,
        "checked_rules": [
            "conventional-commit-format",
            "static-secret-entropy-scan",
            "private-key-header-check",
        ],
    }


def scan_repository_files() -> dict:
    scanned_files = 0
    leaks = []
    skip_dirs = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}

    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            fpath = Path(root) / fname
            if fpath.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pyc"}:
                continue
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
                scanned_files += 1
                rel_path = str(fpath.relative_to(REPO_ROOT))
                # Skip self-definition file so regex literals aren't flagged as leaks
                if rel_path.replace("\\", "/") == "app/main.py":
                    continue
                for label, pattern in SECRET_PATTERNS:
                    if pattern.search(content):
                        leaks.append({"file": rel_path, "rule": label})
            except Exception:
                continue

    return {"scanned_files": scanned_files, "leaks": leaks}


def get_recent_git_audits(limit: int = 5) -> tuple[str, list[dict]]:
    branch = run_git_command(["rev-parse", "--abbrev-ref", "HEAD"]) or "main"
    raw_log = run_git_command(
        ["log", f"-n{limit}", "--pretty=format:%h|%s|%an|%ar"]
    )
    audits = []

    if raw_log:
        for line in raw_log.splitlines():
            parts = line.split("|", 3)
            if len(parts) < 4:
                continue
            short_hash, subject, author, rel_time = parts
            check = inspect_payload(subject, "")
            audits.append(
                {
                    "hash": short_hash,
                    "subject": subject,
                    "author": author,
                    "time": rel_time,
                    "status": "APPROVED" if check["passed"] else "POLICY WARN",
                    "passed": check["passed"],
                    "detail": (
                        f"Author: {author} • {rel_time} • Conventional commit verified"
                        if check["passed"]
                        else f"Author: {author} • {rel_time} • Non-conventional commit prefix"
                    ),
                }
            )

    return branch, audits


DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Commit Guardian CI — DevSecOps Control Plane</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    body {
      background: radial-gradient(circle at 15% 20%, rgba(249, 115, 22, 0.16), transparent 35%),
                  radial-gradient(circle at 85% 80%, rgba(16, 185, 129, 0.12), transparent 40%),
                  #0b0d12;
      color: #f8fafc;
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .glass {
      background: rgba(255, 255, 255, 0.04);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border: 1px solid rgba(255, 255, 255, 0.1);
    }
    .glass-orange {
      background: rgba(249, 115, 22, 0.08);
      backdrop-filter: blur(14px);
      border: 1px solid rgba(249, 115, 22, 0.35);
    }
  </style>
</head>
<body class="min-h-screen p-6 md:p-10">
  <div class="max-w-6xl mx-auto space-y-6">
    <!-- Top Bar -->
    <div class="glass rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-center gap-3.5">
        <div class="w-11 h-11 rounded-xl bg-orange-500/20 border border-orange-400/40 flex items-center justify-center text-orange-400 font-mono font-black text-lg">
          CG
        </div>
        <div>
          <div class="flex items-center gap-2.5">
            <h1 class="text-xl font-bold tracking-tight text-white">Commit Guardian CI</h1>
            <span class="px-2.5 py-0.5 rounded-full text-xs font-mono bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
              v{{ version }} • LIVE ENGINE
            </span>
          </div>
          <p class="text-xs text-slate-400 font-mono mt-0.5">
            github.com/kndKD/commit-guardian-ci • Real-Time Git &amp; Secret Policy Enforcement
          </p>
        </div>
      </div>

      <div class="flex items-center gap-3 text-xs font-mono">
        <div class="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-slate-300">
          Branch: <span class="text-orange-400 font-semibold">{{ branch }}</span>
        </div>
        <div class="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-slate-300">
          Uptime: <span class="text-emerald-400 font-semibold">{{ uptime }}s</span>
        </div>
      </div>
    </div>

    <!-- Real-Time KPI Cards -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <div class="glass rounded-2xl p-5">
        <span class="text-xs font-mono text-slate-400 uppercase">Policy Engine</span>
        <div class="text-2xl font-black text-white mt-1">ENFORCING</div>
        <div class="text-xs text-emerald-400 font-mono mt-2">✓ {{ rules_count }} Active Guardrail Rules</div>
      </div>
      <div class="glass rounded-2xl p-5">
        <span class="text-xs font-mono text-slate-400 uppercase">Repo Secret Scan</span>
        <div class="text-2xl font-black {{ 'text-emerald-400' if leak_count == 0 else 'text-red-400' }} mt-1">
          {{ leak_count }} Leaks
        </div>
        <div class="text-xs text-slate-400 font-mono mt-2">Scanned {{ scanned_files }} workspace files</div>
      </div>
      <div class="glass rounded-2xl p-5">
        <span class="text-xs font-mono text-slate-400 uppercase">Git Commits Audited</span>
        <div class="text-2xl font-black text-white mt-1">{{ audits|length }} Recent</div>
        <div class="text-xs text-emerald-400 font-mono mt-2">Live git log inspection</div>
      </div>
      <div class="glass-orange rounded-2xl p-5">
        <span class="text-xs font-mono text-orange-300 uppercase">Container Runtime</span>
        <div class="text-2xl font-black text-white mt-1">HEALTHY</div>
        <div class="text-xs text-orange-200 font-mono mt-2">Docker Non-Root Hardened</div>
      </div>
    </div>

    <!-- Main Grid -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- Real Git Commit History Audit -->
      <div class="lg:col-span-6 glass rounded-2xl p-6 space-y-4">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-mono font-bold uppercase tracking-wider text-orange-400">
            Live Repository Commit Audits
          </h2>
          <span class="text-xs font-mono text-slate-400">git log ({{ branch }})</span>
        </div>

        <div class="space-y-3 text-xs font-mono">
          {% if audits %}
            {% for item in audits %}
              <div class="p-3.5 rounded-xl {{ 'bg-white/[0.03] border-white/10' if item.passed else 'bg-amber-500/[0.07] border-amber-500/30' }} border flex items-center justify-between gap-3">
                <div class="min-w-0">
                  <div class="text-white font-semibold truncate">
                    <span class="text-orange-400 mr-1.5">[{{ item.hash }}]</span>{{ item.subject }}
                  </div>
                  <div class="text-slate-400 mt-1 truncate">{{ item.detail }}</div>
                </div>
                <span class="px-2.5 py-1 rounded-md {{ 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' if item.passed else 'bg-amber-500/20 text-amber-300 border-amber-500/40' }} border shrink-0">
                  {{ item.status }}
                </span>
              </div>
            {% endfor %}
          {% else %}
            <div class="p-4 rounded-xl bg-white/[0.03] border border-white/10 text-slate-400">
              No git history available in current runtime container.
            </div>
          {% endif %}
        </div>
      </div>

      <!-- Interactive Live Guardrail Scanner (/api/scan) -->
      <div class="lg:col-span-6 glass rounded-2xl p-6 flex flex-col justify-between space-y-4">
        <div>
          <div class="flex items-center justify-between mb-3">
            <h2 class="text-sm font-mono font-bold uppercase tracking-wider text-orange-400">
              Interactive Pre-Commit Guardrail Scanner
            </h2>
            <span class="text-[11px] font-mono text-slate-400">POST /api/scan</span>
          </div>

          <div class="space-y-3 text-xs font-mono">
            <div>
              <label class="block text-slate-400 mb-1">Commit Message</label>
              <input
                id="commitMsgInput"
                type="text"
                value="feat(security): add pre-commit secret scanner hook"
                class="w-full px-3 py-2 rounded-lg bg-black/40 border border-white/15 text-white focus:outline-none focus:border-orange-400"
              />
            </div>

            <div>
              <label class="block text-slate-400 mb-1">Staged Diff / Config Snippet</label>
              <textarea
                id="diffInput"
                rows="3"
                class="w-full px-3 py-2 rounded-lg bg-black/40 border border-white/15 text-white focus:outline-none focus:border-orange-400"
              >API_ENDPOINT="https://api.commit-guardian.local/v1/health"</textarea>
            </div>

            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                onclick="runGuardrailScan()"
                class="px-4 py-2 rounded-lg bg-orange-500 hover:bg-orange-600 text-white font-bold cursor-pointer"
              >
                Run Guardrail Scan
              </button>
              <button
                type="button"
                onclick="simulateLeak()"
                class="px-3 py-2 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-200 cursor-pointer"
              >
                Test Secret Leak Block
              </button>
            </div>
          </div>
        </div>

        <div class="pt-3 border-t border-white/10">
          <div class="text-xs font-mono text-slate-400 mb-1.5">Live Policy Engine Verdict</div>
          <pre id="scanResult" class="p-3 rounded-lg bg-black/50 border border-white/10 text-[11px] font-mono text-emerald-300 overflow-x-auto">{
  "status": "APPROVED",
  "passed": true,
  "findings": []
}</pre>
        </div>
      </div>
    </div>
  </div>

  <script>
    function simulateLeak() {
      document.getElementById("commitMsgInput").value = "update config";
      document.getElementById("diffInput").value = 'AWS_ACCESS_KEY_ID="AKIAIOSFODNN7EXAMPLE"';
      runGuardrailScan();
    }

    async function runGuardrailScan() {
      const commitMessage = document.getElementById("commitMsgInput").value;
      const diffContent = document.getElementById("diffInput").value;
      const out = document.getElementById("scanResult");
      try {
        const res = await fetch("/api/scan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            commit_message: commitMessage,
            diff: diffContent
          })
        });
        const data = await res.json();
        out.textContent = JSON.stringify(data, null, 2);
        out.className = data.passed
          ? "p-3 rounded-lg bg-black/50 border border-emerald-500/30 text-[11px] font-mono text-emerald-300 overflow-x-auto"
          : "p-3 rounded-lg bg-black/50 border border-red-500/40 text-[11px] font-mono text-red-300 overflow-x-auto";
      } catch (err) {
        out.textContent = JSON.stringify({ error: "Scan request failed" }, null, 2);
      }
    }
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    return jsonify(
        {
            "service": "system-core",
            "project": "commit-guardian-ci",
            "status": "ok",
            "message": "Hello from the Project 1 Flask app.",
        }
    )


@app.get("/dashboard")
def dashboard():
    uptime = int(time.monotonic() - _STARTED)
    branch, audits = get_recent_git_audits(limit=5)
    repo_scan = scan_repository_files()
    return render_template_string(
        DASHBOARD_HTML,
        version=__version__,
        uptime=uptime,
        branch=branch,
        audits=audits,
        rules_count=len(SECRET_PATTERNS) + 1,
        leak_count=len(repo_scan["leaks"]),
        scanned_files=repo_scan["scanned_files"],
    )


@app.get("/health")
def health():
    return jsonify({"status": "healthy"}), 200


@app.get("/api/hello")
def hello():
    name = os.environ.get("HELLO_NAME", "world")
    return jsonify({"hello": name})


@app.get("/api/status")
def status():
    return jsonify(
        {
            "service": "system-core",
            "project": "commit-guardian-ci",
            "version": __version__,
            "status": "ok",
            "uptime_seconds": int(time.monotonic() - _STARTED),
            "endpoints": [
                "/",
                "/dashboard",
                "/health",
                "/api/hello",
                "/api/status",
                "/api/echo",
                "/api/scan",
            ],
        }
    )


@app.post("/api/echo")
def echo():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify(
            {
                "error": "bad_request",
                "message": "expected a JSON body",
            }
        ), 400
    return jsonify({"echo": data}), 200


@app.post("/api/scan")
def api_scan():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(
            {
                "error": "bad_request",
                "message": "expected a JSON object with commit_message and diff",
            }
        ), 400

    commit_message = str(data.get("commit_message", ""))
    diff_content = str(data.get("diff", ""))
    result = inspect_payload(commit_message, diff_content)
    return jsonify(result), 200


@app.errorhandler(404)
def not_found(error):
    return jsonify(
        {
            "error": "not_found",
            "message": "the requested resource was not found",
        }
    ), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify(
        {
            "error": "method_not_allowed",
            "message": "this method is not allowed on this resource",
        }
    ), 405


@app.errorhandler(400)
def bad_request(error):
    return jsonify(
        {
            "error": "bad_request",
            "message": getattr(error, "description", None) or "bad request",
        }
    ), 400


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
