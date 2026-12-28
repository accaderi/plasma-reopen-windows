"""plasma-reopen-windows: decisions from outside, for "shutdown --remote DIR".

For a shutdown started from another device (a phone, a script over SSH), where
nobody sits at the screen to answer a save question. The apps that stay open
are listed together in DIR/state.json, and this program waits for a decision
in DIR/answer.json:

  state.json   {"state": "closing" | "waiting" | "off" | "reopening" | "cancelled",
                "token": "...", "blockers": [{"app", "name", "why"}, ...]}
  answer.json  {"token": "...", "close": ["app id", ...]}   end these anyway
               {"token": "...", "cancel": true}             leave the computer on

The token is new for every question, so a late answer to an old one is ignored.
Without an answer in ANSWER_TIME the shutdown is cancelled."""

import json
import os
import secrets
import time

ANSWER_TIME = 900


class Remote:
    def __init__(self, folder):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        self.state_file = os.path.join(folder, "state.json")
        self.answer_file = os.path.join(folder, "answer.json")
        self.last = None
        self.tell("closing")

    def tell(self, state, blockers=(), token=""):
        self.last = state
        with open(self.state_file + ".tmp", "w") as f:
            json.dump({"state": state, "token": token, "blockers": list(blockers)}, f, ensure_ascii=False)
        os.replace(self.state_file + ".tmp", self.state_file)

    def answer(self, token):
        try:
            with open(self.answer_file) as f:
                a = json.load(f)
        except (OSError, ValueError):
            return None
        return a if isinstance(a, dict) and a.get("token") == token else None

    def decide(self, blockers, still_open=None):
        """Show the blockers and wait. Returns the set of app ids to end anyway;
        empty: some closed by themselves meanwhile, look again; None: cancelled."""
        token = secrets.token_hex(4)
        self.tell("waiting", blockers, token)
        ids = {b["app"] for b in blockers}
        end = time.time() + ANSWER_TIME
        while time.time() < end:
            a = self.answer(token)
            if a and a.get("cancel"):
                return None
            if a:
                chosen = ids & set(a.get("close") or [])
                if chosen:
                    self.tell("closing")
                    return chosen
            if still_open and still_open() != ids:
                self.tell("closing")
                return set()
            time.sleep(1)
        return None
