"""pygame window: renders the active screen on a 1920x1080 canvas scaled to the window."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from pathlib import Path

import pygame

from ..client import ChatSession
from ..keystore import KeyStore
from ..storage import Storage
from ..sync import SyncWorker
from .screens import CANVAS_SIZE, ChatScreen, LoginScreen, Screen
from .textedit import Viewport
from .widgets import BLACK, font, load_image

log = logging.getLogger(__name__)

WINDOW_TITLE = "CryptoMessage"
FPS = 30


def initial_window_size() -> tuple[int, int]:
    """Largest 16:9 size that fits in 85% of the main monitor."""
    try:
        desktop = pygame.display.get_desktop_sizes()[0]
    except (pygame.error, IndexError):
        desktop = CANVAS_SIZE
    scale = min(0.85 * desktop[0] / CANVAS_SIZE[0], 0.85 * desktop[1] / CANVAS_SIZE[1], 1.0)
    return max(int(CANVAS_SIZE[0] * scale), 480), max(int(CANVAS_SIZE[1] * scale), 270)


class App:
    def __init__(self, storage: Storage, keystore: KeyStore, poll_interval: float = 1.0) -> None:
        self.storage = storage
        self.keystore = keystore
        self.poll_interval = poll_interval
        pygame.init()
        self.window = pygame.display.set_mode(initial_window_size(), pygame.RESIZABLE)
        pygame.display.set_caption(WINDOW_TITLE)
        pygame.display.set_icon(load_image("logo.png", (64, 87)))
        pygame.key.set_repeat(500, 40)
        pygame.key.start_text_input()
        self.canvas = pygame.Surface(CANVAS_SIZE)
        self.screen: Screen = LoginScreen(self._login, self._make_chat)
        self.running = True

    def _login(self, name: str) -> ChatSession:
        return ChatSession.login(self.storage, self.keystore, name)

    def _make_chat(self, session: ChatSession) -> Screen:
        worker = SyncWorker(session, self.poll_interval)
        worker.start()
        pygame.display.set_caption(f"{WINDOW_TITLE} - {session.username}")
        return ChatScreen(session, worker)

    @property
    def viewport(self) -> Viewport:
        return Viewport.fit(CANVAS_SIZE, self.window.get_size())

    def step(self, events: Iterable[pygame.event.Event]) -> None:
        """Process one frame worth of events and redraw."""
        viewport = self.viewport
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
                return
            if event.type == pygame.VIDEORESIZE:
                self.window = pygame.display.get_surface()
                viewport = self.viewport
            pos = getattr(event, "pos", None)
            if event.type == pygame.MOUSEWHEEL and pos is None:
                pos = pygame.mouse.get_pos()
            self.screen.handle(event, viewport.to_canvas(pos) if pos else None)
            next_screen = self.screen.next_screen()
            if next_screen is not None:
                self.screen.close()
                self.screen = next_screen
        self.render()

    def render(self) -> None:
        self.screen.draw(self.canvas)
        viewport = self.viewport
        self.window.fill(BLACK)
        scaled = pygame.transform.smoothscale(self.canvas, (viewport.width, viewport.height))
        self.window.blit(scaled, (viewport.offset_x, viewport.offset_y))
        pygame.display.flip()

    def save_screenshot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(self.canvas, str(path))

    def run(self, max_frames: int | None = None) -> None:
        clock = pygame.time.Clock()
        frames = 0
        try:
            while self.running and (max_frames is None or frames < max_frames):
                self.step(pygame.event.get())
                clock.tick(FPS)
                frames += 1
        finally:
            self.close()

    def close(self) -> None:
        self.screen.close()
        # Cached fonts/surfaces become invalid once pygame shuts down.
        font.cache_clear()
        load_image.cache_clear()
        pygame.quit()
