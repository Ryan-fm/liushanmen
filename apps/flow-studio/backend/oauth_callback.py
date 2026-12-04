import base64
import hashlib
import json
import os
import secrets
import sys
import fcntl
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from settings import AUTH_DIR as root, STATE_DIR
root.mkdir(parents=True,exist_ok=True,mode=0o700)
os.umask(0o077)
from settings import X_CLIENT_ID as client, X_OWNER
redirect = "http://127.0.0.1:18763/callback"
verifier = secrets.token_urlsafe(64)
state = secrets.token_urlsafe(32)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
extended = "--interactions" in sys.argv
scope = "tweet.read users.read tweet.write offline.access" + (" follows.read follows.write" if extended else "")
params = dict(response_type="code", client_id=client, redirect_uri=redirect, scope=scope, state=state, code_challenge=challenge, code_challenge_method="S256")
class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if url.path != '/callback' or query.get('state') != [state] or not query.get('code'):
            self.send_error(400)
            return
        data = dict(grant_type='authorization_code', code=query['code'][0], redirect_uri=redirect, client_id=client, code_verifier=verifier)
        try:
            req = Request('https://api.x.com/2/oauth2/token', data=urlencode(data).encode())
            with urlopen(req, timeout=20) as response:
                tokens = json.load(response)
            from x_client import api
            if api("users/me",tokens["access_token"])["data"]["username"].lower() != X_OWNER.lower():
                self.send_error(403, "Choose the configured X account")
                return
            with (root / "publish.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                temp = root / "oauth-tokens.tmp"
                temp.write_text(json.dumps(tokens))
                temp.replace(root / "tokens.json")
            (STATE_DIR/"x-disconnected").unlink(missing_ok=True)
            self.server.done = True
        except Exception as exc:
            print('Exchange failed',type(exc).__name__,getattr(exc,'code',''),flush=True)
            self.send_error(502)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'X authorization received. You can close this tab.')
server = HTTPServer(('127.0.0.1',18763), Callback)
server.done = False
(root / ('interaction-authorize-url' if extended else 'authorize-url')).write_text('https://x.com/i/oauth2/authorize?' + urlencode(params))
while not server.done:
    server.handle_request()
