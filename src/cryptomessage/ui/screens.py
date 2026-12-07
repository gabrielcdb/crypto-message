"""Login and chat screens. Layout coordinates are on the 1920x1080 canvas."""

from __future__ import annotations

import time
from collections.abc import Callable

import pygame

from ..client import ChatError, ChatSession, Message
from ..storage import StorageError
from ..sync import SyncWorker
from .textedit import wrap_text
from .widgets import (
    BLACK,
    DARK_GREEN,
    ERROR_RED,
    GREY,
    LIGHT_GREEN,
    WHITE,
    ImageButton,
    Label,
    ScrollArea,
    TextInput,
    font,
    load_image,
)

CANVAS_SIZE = (1920, 1080)
STATUS_SECONDS = 5.0


def cursor_blink() -> bool:
    return time.monotonic() % 1.0 < 0.5


class Screen:
    """Base class: ``handle`` receives events with positions already on the canvas."""

    def handle(self, event: pygame.event.Event, pos: tuple[int, int] | None) -> None: ...

    def draw(self, canvas: pygame.Surface) -> None: ...

    def next_screen(self) -> Screen | None:
        return None

    def close(self) -> None: ...


class LoginScreen(Screen):
    def __init__(
        self,
        login: Callable[[str], ChatSession],
        make_chat: Callable[[ChatSession], Screen],
    ) -> None:
        self._login = login
        self._make_chat = make_chat
        self._next: Screen | None = None
        self.logo = load_image("logo.png", (250, 340))
        self.title = Label((550, 580, 800, 100), "Enter your username", 80, BLACK)
        self.input = TextInput((750, 700, 400, 100), 60, DARK_GREEN, LIGHT_GREEN, "center", 24)
        self.input.focused = True
        self.status = Label((360, 820, 1200, 60), "", 40, ERROR_RED)

    def handle(self, event: pygame.event.Event, pos: tuple[int, int] | None) -> None:
        if event.type in (pygame.KEYDOWN, pygame.TEXTINPUT) and self.input.handle_key(event):
            self.submit()

    def submit(self) -> None:
        name = self.input.buffer.text.strip()
        if not name:
            return
        try:
            session = self._login(name)
        except (ChatError, StorageError) as exc:
            self.status.text = str(exc)
            return
        self._next = self._make_chat(session)

    def next_screen(self) -> Screen | None:
        return self._next

    def draw(self, canvas: pygame.Surface) -> None:
        canvas.fill(LIGHT_GREEN)
        canvas.blit(self.logo, (820, 200))
        self.title.draw(canvas)
        self.input.draw(canvas, cursor_blink())
        self.status.draw(canvas)


class ChatScreen(Screen):
    LEFT_PANEL_WIDTH = 400
    CONTACT_HEIGHT = 50
    MESSAGE_FONT = 35
    MESSAGE_GAP = 10

    def __init__(self, session: ChatSession, worker: SyncWorker) -> None:
        self.session = session
        self.worker = worker
        self.username = Label((0, 0, 400, 100), session.username, 80, DARK_GREEN)
        self.add_button = ImageButton((20, 100, 80, 80), "add_button.png", "add_button_clicked.png")
        self.add_input = TextInput(
            (120, 100, 250, 80), 40, BLACK, LIGHT_GREEN, max_length=24, placeholder="Add contact"
        )
        self.contacts = ScrollArea((0, 200, 400, 850), step=self.CONTACT_HEIGHT)
        self.header = Label((500, 110, 1200, 70), "", 34, DARK_GREEN, align="left")
        self.messages = ScrollArea((500, 200, 1200, 600))
        self.message_input = TextInput(
            (500, 900, 1000, 80), 35, BLACK, WHITE, placeholder="Write a message"
        )
        self.send_button = ImageButton(
            (1510, 900, 80, 80), "send_button.png", "send_button_clicked.png"
        )
        self.status = Label((500, 990, 1200, 60), "", 32, ERROR_RED, align="left")
        self._status_until = 0.0
        self._last_error = ""
        self._pressed: object | None = None
        self._pressed_contact: str | None = None
        self._rows_cache: tuple[int, list[tuple[list[str], tuple[int, int, int]]]] = (-1, [])

    # ------------------------------------------------------------------ actions
    def show_status(self, text: str) -> None:
        self.status.text = text
        self._status_until = time.monotonic() + STATUS_SECONDS

    def select_contact(self, name: str) -> None:
        if name != self.worker.snapshot().peer:
            self.messages.offset = 0
            self.worker.select_peer(name)

    def add_contact(self) -> None:
        name = self.add_input.buffer.clear().strip()
        if name:
            self.worker.add_contact(name)

    def send_message(self) -> None:
        text = self.message_input.buffer.text.strip()
        if not text:
            return
        if self.worker.send(text):
            self.message_input.buffer.clear()
            self.messages.offset = 0
        else:
            self.show_status("Select a contact first")

    def focus(self, widget: TextInput | None) -> None:
        self.add_input.focused = widget is self.add_input
        self.message_input.focused = widget is self.message_input

    def contact_at(self, pos: tuple[int, int]) -> str | None:
        if not self.contacts.rect.collidepoint(pos):
            return None
        index = (pos[1] - self.contacts.rect.top + self.contacts.offset) // self.CONTACT_HEIGHT
        names = self.worker.snapshot().contacts
        return names[index] if 0 <= index < len(names) else None

    # ------------------------------------------------------------------- events
    def handle(self, event: pygame.event.Event, pos: tuple[int, int] | None) -> None:
        if event.type in (pygame.KEYDOWN, pygame.TEXTINPUT):
            for widget, action in (
                (self.add_input, self.add_contact),
                (self.message_input, self.send_message),
            ):
                if widget.focused and widget.handle_key(event):
                    action()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and pos:
            self._pressed = self._hit(pos)
            self._pressed_contact = self.contact_at(pos)
            if isinstance(self._pressed, ImageButton):
                self._pressed.pressed = True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and pos:
            self._release(pos)
        elif event.type == pygame.MOUSEWHEEL and pos:
            if self.contacts.rect.collidepoint(pos):
                total = len(self.worker.snapshot().contacts) * self.CONTACT_HEIGHT
                self.contacts.scroll(-event.y, total)
            elif self.messages.rect.collidepoint(pos):
                self.messages.scroll(event.y, self._messages_height())

    def _hit(self, pos: tuple[int, int]) -> object | None:
        for widget in (self.add_button, self.add_input, self.send_button, self.message_input):
            if widget.rect.collidepoint(pos):
                return widget
        return None

    def _release(self, pos: tuple[int, int]) -> None:
        pressed, self._pressed = self._pressed, None
        self.add_button.pressed = self.send_button.pressed = False
        if pressed is not None and pressed is self._hit(pos):
            if pressed is self.add_button:
                self.add_contact()
                self.focus(self.add_input)
            elif pressed is self.send_button:
                self.send_message()
                self.focus(self.message_input)
            elif isinstance(pressed, TextInput):
                self.focus(pressed)
            return
        contact = self.contact_at(pos)
        if contact is not None and contact == self._pressed_contact:
            self.select_contact(contact)
            self.focus(self.message_input)
        else:
            self.focus(None)

    # ------------------------------------------------------------------ drawing
    def _message_rows(self) -> list[tuple[list[str], tuple[int, int, int]]]:
        snapshot = self.worker.snapshot()
        if self._rows_cache[0] == snapshot.version:
            return self._rows_cache[1]
        message_font = font(self.MESSAGE_FONT)
        width = self.messages.rect.width - 40
        rows = []
        items: list[tuple[str, Message | None]] = [(m.text, m) for m in snapshot.messages]
        items += [(text, None) for text in snapshot.pending]
        for text, message in items:
            if message is None:
                stamp, color = "sending...", GREY
            else:
                stamp = message.sent_at.astimezone().strftime("%d-%m-%Y %H:%M:%S")
                color = DARK_GREEN if message.sender == self.session.username else BLACK
            lines = wrap_text(f"{stamp}    {text}", lambda s: message_font.size(s)[0], width)
            rows.append((lines, color))
        self._rows_cache = (snapshot.version, rows)
        return rows

    def _row_height(self, lines: list[str]) -> int:
        return len(lines) * font(self.MESSAGE_FONT).get_linesize() + 10

    def _messages_height(self) -> int:
        rows = self._message_rows()
        return sum(self._row_height(lines) + self.MESSAGE_GAP for lines, _ in rows)

    def draw(self, canvas: pygame.Surface) -> None:
        snapshot = self.worker.snapshot()
        if snapshot.error and snapshot.error != self._last_error:
            self.show_status(snapshot.error)
        self._last_error = snapshot.error
        if time.monotonic() > self._status_until:
            self.status.text = ""

        canvas.fill(LIGHT_GREEN)
        pygame.draw.rect(canvas, WHITE, (0, 0, self.LEFT_PANEL_WIDTH, CANVAS_SIZE[1]))
        self.username.draw(canvas)
        self.add_button.draw(canvas)
        self.add_input.draw(canvas, cursor_blink())
        self._draw_contacts(canvas, snapshot.contacts, snapshot.peer)

        if snapshot.peer:
            self.header.text = f"{snapshot.peer}   -   key fingerprint: {snapshot.fingerprint}"
        else:
            self.header.text = "Select a contact, or add one with the + button"
        self.header.draw(canvas)
        self._draw_messages(canvas)
        self.message_input.draw(canvas, cursor_blink())
        self.send_button.draw(canvas)
        self.status.draw(canvas)

    def _draw_contacts(self, canvas: pygame.Surface, names: tuple[str, ...], peer: str | None):
        area = self.contacts.rect
        canvas.set_clip(area)
        for index, name in enumerate(names):
            top = area.top + index * self.CONTACT_HEIGHT - self.contacts.offset
            row = pygame.Rect(area.left + 10, top, area.width - 20, self.CONTACT_HEIGHT)
            if name == peer:
                pygame.draw.rect(canvas, LIGHT_GREEN, row)
            Label(tuple(row), name, 50, BLACK, align="left").draw(canvas)
        canvas.set_clip(None)

    def _draw_messages(self, canvas: pygame.Surface) -> None:
        area = self.messages.rect
        message_font = font(self.MESSAGE_FONT)
        canvas.set_clip(area)
        bottom = area.bottom + self.messages.offset
        for lines, color in reversed(self._message_rows()):
            height = self._row_height(lines)
            top = bottom - height
            if top < area.bottom and bottom > area.top:
                pygame.draw.rect(canvas, color, (area.left + 10, top, area.width - 20, height))
                for i, line in enumerate(lines):
                    rendered = message_font.render(line, True, WHITE)
                    canvas.blit(
                        rendered, (area.left + 20, top + 5 + i * message_font.get_linesize())
                    )
            bottom = top - self.MESSAGE_GAP
            if bottom < area.top:
                break
        canvas.set_clip(None)

    def close(self) -> None:
        self.worker.stop()
