# CryptoMessage

[![CI](https://github.com/gabrielcdb/crypto-message/actions/workflows/ci.yml/badge.svg)](https://github.com/gabrielcdb/crypto-message/actions/workflows/ci.yml)

An end-to-end encrypted desktop chat written in Python. The UI is drawn with
[pygame-ce](https://pyga.me/) and a [Firebase Realtime Database](https://firebase.google.com/docs/database)
is used as a dumb relay: it stores public keys, contact lists and ciphertext, never
plaintext or private keys.

![Chat window](docs/screenshot.png)

## Features

- Pick a username: on first login a key pair is generated and the public key is published.
- Add contacts by username; someone who writes to you appears in your list automatically.
- Messages are encrypted on your machine before being uploaded, and decrypted by the recipient.
- Each conversation shows the contact's **key fingerprint** so you can compare it out of band.
- Contact keys are **pinned on first use**: if a published key later changes, the app refuses
  to talk to that contact instead of silently encrypting to an attacker.
- Network calls run in a background thread, so the UI never freezes.
- Resizable window (the 1920x1080 layout is scaled and letterboxed).
- Offline mode (`--backend memory`) to try the UI without any database.

## Security

**Short version: the message encryption uses standard, vetted primitives, but this is a
portfolio/learning project that has not been audited. Do not rely on it for anything sensitive.**

### What is protected

| Primitive | Use |
| --- | --- |
| X25519 (Curve25519 Diffie-Hellman) | long-term identity key per user |
| HKDF-SHA256 | derives a per-conversation 256-bit key from the X25519 shared secret, bound to both usernames |
| AES-256-GCM | encrypts each message with a random 96-bit nonce; sender, recipient and message id are authenticated as associated data |

All primitives come from the [`cryptography`](https://cryptography.io/) library; nothing is
hand-rolled. Both participants derive the same conversation key, so each side can read the whole
conversation (including its own sent messages) while the relay only stores ciphertext. Messages
that fail authentication (tampered, replayed under another id, or garbage) are skipped.

### What is *not* protected (known limitations)

- **No server-side authentication.** The relay is an open Firebase database: anybody who knows
  its URL can read the metadata and write to it. Usernames are only protected by the private key
  stored on your computer, so a malicious writer can delete data, squat usernames, or replace a
  published key (detected by pinning for contacts you already talked to).
- **Key authenticity relies on you.** Pinning (trust on first use) detects a key that *changes*,
  but if the very first key you fetch is already an attacker's, you will not notice unless you
  compare fingerprints with your contact through another channel.
- **Metadata is visible**: who talks to whom, when and how often (message ids start with a
  timestamp), and approximate message lengths.
- **No forward secrecy**: conversation keys are derived from long-term keys, so stealing a private
  key decrypts all past and future messages of that user (Signal's Double Ratchet solves this).
- **Private keys are stored unencrypted** in `~/.cryptomessage/keys/` (`0600` on Unix). They are
  bound to one computer: there is no multi-device support or key backup.
- No deletion/edit of messages, no rate limiting, no protection of the relay against spam.

### History: the original Merkle-Hellman knapsack cipher

The first version of this app (2022) used a homemade implementation of the
**Merkle-Hellman knapsack cryptosystem** (1978):

1. The private key is a *superincreasing* sequence `w` (each term larger than the sum of the
   previous ones), a modulus `n > sum(w)` and a multiplier `a` coprime with `n`.
2. The public key is `b_i = a * w_i mod n`, which hides the easy structure.
3. A 32-bit block `x` is encrypted as `c = sum(x_i * b_i)`.
4. The owner computes `c * a^-1 mod n = sum(x_i * w_i)` and solves that easy subset sum greedily.

It is an elegant idea, but it was **broken by Shamir in 1982** (and lattice/LLL attacks break it in
practice); the app's parameters (32 terms, a modulus of about 34 bits) were also tiny. The original
version additionally uploaded every user's private key and their sent messages in plaintext to the
database, and let anybody log in as any username. This rewrite replaces all of that. A cleaned-up
copy of the knapsack cipher is kept in
[`src/cryptomessage/knapsack.py`](src/cryptomessage/knapsack.py) **for educational purposes only**;
the app does not use it.

## Installation

Requires Python 3.10+.

```bash
git clone https://github.com/gabrielcdb/crypto-message.git
cd crypto-message
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -e .
```

## Configuration

The app needs a Firebase Realtime Database URL. No URL is shipped with the code.

1. Create a Firebase project and a Realtime Database (Firebase console > Build > Realtime Database).
2. Give the app the database URL, either:
   - with an environment variable:
     ```bash
     export CRYPTOMESSAGE_FIREBASE_URL=https://<your-project>-default-rtdb.firebaseio.com
     # optional: a database secret / ID token sent as ?auth=...
     export CRYPTOMESSAGE_FIREBASE_AUTH=...
     ```
   - or by copying [`config.example.ini`](config.example.ini) to `config.ini` (gitignored) in the
     directory you start the app from, or to `~/.cryptomessage/config.ini`, or passing
     `--config path/to/config.ini`.

The environment variable takes precedence over the file. The database must allow reads and writes
for the app (e.g. test-mode rules); see the security section for what that implies.

| Setting | Default | Purpose |
| --- | --- | --- |
| `CRYPTOMESSAGE_FIREBASE_URL` | none | relay database URL |
| `CRYPTOMESSAGE_FIREBASE_AUTH` | none | optional auth token |
| `CRYPTOMESSAGE_HOME` / `--data-dir` | `~/.cryptomessage` | private keys, pinned contact keys, config |

## Usage

```bash
cryptomessage                      # or: python -m cryptomessage
cryptomessage --backend memory     # offline demo, nothing leaves the process
cryptomessage --help
```

- **Login screen**: type a username (letters and digits, up to 24) and press Enter. A new
  username is registered; an existing one only works on the computer that holds its key.
- **Add a contact**: type their username in the "Add contact" box and press Enter or click `+`.
- **Chat**: click a contact, type in the bottom box, press Enter or click the arrow.
- Mouse wheel scrolls the contact list and the conversation; Left/Right/Home/End/Delete edit text.

## Architecture

```
src/cryptomessage/
  __main__.py     CLI entry point (argparse), picks the storage backend
  config.py       Firebase URL from env var or config.ini
  storage.py      Storage interface + FirebaseStorage (REST via requests) + MemoryStorage
  crypto.py       X25519 / HKDF / AES-GCM helpers (cryptography library)
  keystore.py     local private keys and pinned contact keys
  client.py       ChatSession: login, contacts, send, read conversation (no UI code)
  sync.py         SyncWorker thread: polling + outgoing queue, immutable snapshots for the UI
  knapsack.py     the original Merkle-Hellman cipher, educational only
  ui/
    textedit.py   pure helpers: text buffer, word wrap, window/canvas mapping
    widgets.py    labels, text inputs, image buttons, scroll areas
    screens.py    login and chat screens
    app.py        window, event loop, canvas scaling
  assets/         logo and button images
```

Relay data layout (JSON tree):

```
users/<name>/public_key                -> base64 X25519 public key
users/<name>/contacts/<other>          -> true
messages/<sender>/<recipient>/<msg_id> -> {"ciphertext": base64(nonce | AES-GCM ciphertext)}
```

The Firebase backend only uses `GET`/`PUT`/`DELETE` on `<url>/<path>.json`, so any service
exposing the same tiny interface could replace it.

## Testing

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                       # unit + integration tests, headless (SDL dummy driver)
pytest -m network            # optional: round trip against the database in CRYPTOMESSAGE_FIREBASE_URL
python scripts/render_screenshot.py   # regenerate docs/screenshot.png headlessly
```

- `tests/unit`: crypto primitives, knapsack cipher, storage backends (Firebase REST with a fake
  HTTP session), config resolution, key store, chat logic, text editing helpers, sync worker.
- `tests/integration`: two clients exchanging encrypted messages through the in-memory relay
  (directly and through background sync threads), and the real pygame UI driven with synthetic
  events: login, add a contact, send and receive messages, error display, CLI start-up.

## License

[MIT](LICENSE)
