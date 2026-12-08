from http.server import BaseHTTPRequestHandler
import base64
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BLOBS = {
    "GEMINI_API_KEY": {"salt": "5uShGRscV+YyfOMNLIQWZA==", "ct": "uhW14HytsRBjSCQSzr9ZBRArDVpmPjyfFarJqmnw0jL9rRh9cYfr6w==", "tag": "t5JWqToqIJ3DRZkaEsdHcjb3jfMSDGnfGMb7twG3eTE="},
    "META_ACCESS_TOKEN": {"salt": "fips0F0d5EnGe/GApRlSmw==", "ct": "jNV3MJEMr5ulWRs2s/LypKuRmBorRtWnoIg2+6fc8NvIJjg97dm95Q==", "tag": "+/u26x82ZQCTe1BoUMVbgl2Cl/T3eCpA9+/tn4maMyk="},
}


def decrypt_github_token(env=None) -> str:
    env = env if env is not None else os.environ
    for env_name, blob in BLOBS.items():
        secret = (env.get(env_name) or "").strip()
        if not secret:
            continue
        salt = base64.b64decode(blob["salt"])
        ct = base64.b64decode(blob["ct"])
        tag = base64.b64decode(blob["tag"])
        dk = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, 200_000, dklen=64)
        enc_k, mac_k = dk[:32], dk[32:]
        exp_tag = hmac.new(mac_k, salt + ct, hashlib.sha256).digest()
        if hmac.compare_digest(tag, exp_tag):
            ks = hashlib.sha256(enc_k + b"\x00").digest() + hashlib.sha256(enc_k + b"\x01").digest()
            return bytes(a ^ b for a, b in zip(ct, ks[:len(ct)])).decode("utf-8")
    raise RuntimeError("No matching server secret found to decrypt dispatch credentials")


def dispatch_workflows(gh_token: str, targets=None) -> dict:
    if targets is None:
        targets = [
            ("josemiguelotaduy-ctrl/nahia-dashboard", "update.yml"),
            ("josemiguelotaduy-ctrl/nahia-ads-test", "update.yml"),
        ]
    results = {}
    for repo, wf in targets:
        url = f"https://api.github.com/repos/{repo}/actions/workflows/{wf}/dispatches"
        req = urllib.request.Request(
            url,
            data=json.dumps({"ref": "main"}).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {gh_token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "NahiaVercelCloudCron/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                results[repo] = resp.status
        except urllib.error.HTTPError as e:
            results[repo] = f"HTTP {e.code}"
    return results


def is_authorized(headers, query_str: str, env=None) -> bool:
    env = env if env is not None else os.environ
    ua = headers.get("User-Agent", "")
    if ua.startswith("vercel-cron/"):
        return True
    qs = urllib.parse.parse_qs(query_str)
    provided = (qs.get("key") or [""])[0]
    for env_name in ("GEMINI_API_KEY", "META_ACCESS_TOKEN"):
        sec = (env.get(env_name) or "").strip()
        if sec:
            expected = hmac.new(sec.encode("utf-8"), b"nahia-refresh", hashlib.sha256).hexdigest()[:16]
            if provided and hmac.compare_digest(provided, expected):
                return True
    return False


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if not is_authorized(self.headers, parsed.query):
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": False, "error": "unauthorized"}).encode("utf-8"))
            return
        try:
            tok = decrypt_github_token()
            res = dispatch_workflows(tok)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True, "dispatched": res}).encode("utf-8"))
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode("utf-8"))
