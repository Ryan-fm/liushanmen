import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from settings import AUTH_DIR as root
from settings import X_CLIENT_ID as client


def api(path, token, payload=None):
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    body = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request("https://api.x.com/2/" + path, data=body, headers=headers), timeout=25) as response:
        return json.load(response)

def identity(tokens):
    try:
        return api("users/me", tokens["access_token"])["data"]["username"]
    except HTTPError as exc:
        if exc.code != 401:
            raise
    form = urlencode(dict(grant_type="refresh_token", client_id=client, refresh_token=tokens["refresh_token"]))
    with urlopen(Request("https://api.x.com/2/oauth2/token", data=form.encode()), timeout=25) as response:
        tokens.update(json.load(response))
    tmp = root / "tokens.tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(tokens, f)
    tmp.replace(root / "tokens.json")
    return api("users/me", tokens["access_token"])["data"]["username"]
