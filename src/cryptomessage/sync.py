"""Background thread that keeps the UI in sync with the relay.

Network calls never run on the UI thread: the worker periodically refreshes the
contact list and the active conversation, and sends queued messages. The UI
reads an immutable :class:`Snapshot` every frame.
"""

from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass, field

from .client import ChatError, ChatSession, Message
from .storage import StorageError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    contacts: tuple[str, ...] = ()
    peer: str | None = None
    messages: tuple[Message, ...] = ()
    pending: tuple[str, ...] = ()
    fingerprint: str = ""
    error: str = ""
    version: int = 0


@dataclass
class _Command:
    kind: str  # "send" | "add_contact"
    peer: str
    text: str = ""
    done: threading.Event = field(default_factory=threading.Event)


class SyncWorker(threading.Thread):
    def __init__(self, session: ChatSession, poll_interval: float = 1.0) -> None:
        super().__init__(name="cryptomessage-sync", daemon=True)
        self.session = session
        self.poll_interval = poll_interval
        self._commands: queue.Queue[_Command] = queue.Queue()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._wake = threading.Event()
        self._peer: str | None = None
        self._pending: list[str] = []
        self._snapshot = Snapshot()

    # ------------------------------------------------------------ UI thread API
    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snapshot

    def select_peer(self, peer: str) -> None:
        with self._lock:
            self._peer = peer
            self._pending = []
            self._snapshot = Snapshot(
                contacts=self._snapshot.contacts, peer=peer, version=self._snapshot.version + 1
            )
        self._wake.set()

    def send(self, text: str) -> bool:
        with self._lock:
            peer = self._peer
            if peer is None:
                return False
            self._pending.append(text)
            self._publish(pending=tuple(self._pending))
        self._commands.put(_Command("send", peer, text))
        self._wake.set()
        return True

    def add_contact(self, name: str) -> threading.Event:
        command = _Command("add_contact", name)
        self._commands.put(command)
        self._wake.set()
        return command.done

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        self._wake.set()
        if self.is_alive():
            self.join(timeout)

    # -------------------------------------------------------------- worker side
    def _publish(self, **changes: object) -> None:
        """Replace the snapshot (caller must hold the lock)."""
        values = {**self._snapshot.__dict__, **changes, "version": self._snapshot.version + 1}
        self._snapshot = Snapshot(**values)

    def run(self) -> None:
        while not self._stop_event.is_set():
            self.step()
            self._wake.wait(self.poll_interval)
            self._wake.clear()

    def step(self) -> None:
        """One synchronisation round (public so tests can drive it without a thread)."""
        error = ""
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            try:
                if command.kind == "send":
                    self.session.send(command.peer, command.text)
                else:
                    self.session.add_contact(command.peer)
            except (ChatError, StorageError) as exc:
                error = str(exc)
                log.warning("%s failed: %s", command.kind, exc)
            finally:
                if command.kind == "send":
                    with self._lock:
                        if command.peer == self._peer and command.text in self._pending:
                            self._pending.remove(command.text)
                command.done.set()

        with self._lock:
            peer = self._peer
        try:
            contacts = tuple(self.session.contacts())
            messages: tuple[Message, ...] = ()
            fingerprint = ""
            if peer is not None:
                messages = tuple(self.session.conversation(peer))
                fingerprint = self.session.fingerprint(peer)
        except (ChatError, StorageError) as exc:
            log.warning("Sync failed: %s", exc)
            with self._lock:
                self._publish(error=str(exc))
            return

        with self._lock:
            if peer != self._peer:  # selection changed while we were fetching
                self._publish(contacts=contacts, error=error)
                return
            self._publish(
                contacts=contacts,
                messages=messages,
                pending=tuple(self._pending),
                fingerprint=fingerprint,
                error=error,
            )
