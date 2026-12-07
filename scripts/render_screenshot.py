"""Render docs/screenshot.png headlessly with a scripted conversation (memory backend).

Usage: python scripts/render_screenshot.py [output.png]
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from cryptomessage.client import ChatSession
from cryptomessage.keystore import KeyStore
from cryptomessage.storage import MemoryStorage
from cryptomessage.ui.app import App

CONVERSATION = [
    ("bob", "alice", "Hey Alice! Did you try the new version of CryptoMessage?"),
    ("alice", "bob", "Yes! Messages are now encrypted with X25519 + AES-256-GCM."),
    ("bob", "alice", "And the server only ever sees ciphertext?"),
    (
        "alice",
        "bob",
        "Exactly. Private keys never leave our computers. Compare the fingerprint "
        "at the top of the window with mine to make sure nobody swapped my key.",
    ),
    ("bob", "alice", "Matches on my side. See you tonight!"),
]


def main() -> None:
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/screenshot.png")
    start = datetime(2024, 5, 18, 17, 30, tzinfo=timezone.utc)
    ticks = iter(start + timedelta(minutes=2 * i) for i in range(100))
    storage = MemoryStorage()
    with tempfile.TemporaryDirectory() as tmp:
        sessions = {
            name: ChatSession.login(storage, KeyStore(Path(tmp) / name), name, lambda: next(ticks))
            for name in ("alice", "bob", "carol", "dave")
        }
        sessions["alice"].add_contact("carol")
        sessions["alice"].add_contact("dave")
        for sender, recipient, text in CONVERSATION:
            sessions[sender].send(recipient, text)

        app = App(storage, KeyStore(Path(tmp) / "alice"), poll_interval=0.05)
        app.step([pygame.event.Event(pygame.TEXTINPUT, text="alice")])
        app.step([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="\r")])
        app.screen.select_contact("bob")
        app.screen.focus(app.screen.message_input)
        app.screen.message_input.buffer.insert("Perfect, see you!")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and len(app.screen.worker.snapshot().messages) < 5:
            time.sleep(0.05)
        app.render()
        app.save_screenshot(output)
        app.close()
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
