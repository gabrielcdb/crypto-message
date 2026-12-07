"""Pure helpers for the UI: editable text buffer, word wrapping, window scaling."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class TextBuffer:
    """Single-line text with a cursor (index between characters)."""

    text: str = ""
    cursor: int = 0
    max_length: int = 2000

    def insert(self, chars: str) -> None:
        chars = "".join(c for c in chars if c.isprintable())
        room = self.max_length - len(self.text)
        chars = chars[: max(room, 0)]
        self.text = self.text[: self.cursor] + chars + self.text[self.cursor :]
        self.cursor += len(chars)

    def backspace(self) -> None:
        if self.cursor > 0:
            self.text = self.text[: self.cursor - 1] + self.text[self.cursor :]
            self.cursor -= 1

    def delete(self) -> None:
        self.text = self.text[: self.cursor] + self.text[self.cursor + 1 :]

    def left(self) -> None:
        self.cursor = max(0, self.cursor - 1)

    def right(self) -> None:
        self.cursor = min(len(self.text), self.cursor + 1)

    def home(self) -> None:
        self.cursor = 0

    def end(self) -> None:
        self.cursor = len(self.text)

    def clear(self) -> str:
        """Empty the buffer and return its previous content."""
        text, self.text, self.cursor = self.text, "", 0
        return text


def wrap_text(text: str, measure: Callable[[str], int], width: int) -> list[str]:
    """Greedy word wrap; words longer than ``width`` are split by character."""
    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if measure(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = ""
        for char in word:
            if current and measure(current + char) > width:
                lines.append(current)
                current = ""
            current += char
    lines.append(current)
    return lines


def visible_slice(text: str, cursor: int, measure: Callable[[str], int], width: int) -> int:
    """Index of the first character to draw so the cursor stays inside ``width``."""
    start = 0
    while start < cursor and measure(text[start:cursor]) > width:
        start += 1
    return start


@dataclass(frozen=True)
class Viewport:
    """Letterboxed placement of the fixed-size canvas inside the window."""

    scale: float
    offset_x: int
    offset_y: int
    width: int
    height: int

    @classmethod
    def fit(cls, canvas: tuple[int, int], window: tuple[int, int]) -> Viewport:
        scale = min(window[0] / canvas[0], window[1] / canvas[1])
        width, height = round(canvas[0] * scale), round(canvas[1] * scale)
        return cls(scale, (window[0] - width) // 2, (window[1] - height) // 2, width, height)

    def to_canvas(self, pos: tuple[int, int]) -> tuple[int, int]:
        return (
            int((pos[0] - self.offset_x) / self.scale),
            int((pos[1] - self.offset_y) / self.scale),
        )
