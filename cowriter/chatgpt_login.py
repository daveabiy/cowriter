#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sign in with ChatGPT on THIS machine (e.g. your laptop) for a Cowriter server running elsewhere.

The OpenAI sign-in redirects to http://127.0.0.1:<port>/auth/callback, which only reaches the
machine that owns your browser. Run this helper there, then copy the printed credential files to
the Cowriter host. Only profile/active files are copied; the remote host keeps its own host id.
Requires: pip install cryptography. Credentials are stored under ~/.config/cowriter/chatgpt (0700).
"""
import sys
import time

import chatgpt_auth as ca


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else "USER@HOST"
    mgr = ca.ChatGPTManager()
    info = mgr.start_login(new_profile=True)
    print("Complete the sign-in in your browser. If it did not open, visit:\n")
    print(info["auth_url"], "\n")
    while mgr.login_status(info["login_id"]) == "waiting":
        time.sleep(1)
    status = mgr.status()
    if status["state"] != "usage_authorized":
        print("Sign-in did not complete:", (status.get("error") or {}).get("message", status["state"]))
        return 1
    acct = status["account"]
    d = mgr.store.dir
    print(f"Signed in as {acct.get('email')}. Copy the credentials to the Cowriter host:\n")
    print(f"  ssh {host} 'mkdir -p -m 700 ~/.config/cowriter/chatgpt'")
    print(f"  scp -p {d}/profile-{acct['id']}.json {d}/chatgpt-active.json {host}:.config/cowriter/chatgpt/")
    print(f"  ssh {host} 'chmod 600 ~/.config/cowriter/chatgpt/*.json'")
    print("\nThe Cowriter host now owns token refresh; sign out here afterwards to avoid sharing a rotating token.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
