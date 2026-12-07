"""Small pygame widgets drawn on a fixed 1920x1080 canvas."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import pygame

from .textedit import TextBuffer, visible_slice

ASSETS = Path(__file__).resolve().parent.parent / "assets"

LIGHT_GREEN = (235, 239, 233)
DARK_GREEN = (89, 106, 90)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GREY = (150, 150, 150)
ERROR_RED = (190, 40, 40)

Color = tuple[int, int, int]


@cache
def font(size: int) -> pygame.font.Font:
    return pygame.font.Font(None, size)


@cache
def load_image(name: str, size: tuple[int, int]) -> pygame.Surface:
    image = pygame.image.load(str(ASSETS / name))
    if pygame.display.get_surface() is not None:
        image = image.convert_alpha()
    return pygame.transform.smoothscale(image, size)


def blit_text(
    surface: pygame.Surface,
    text: str,
    rect: pygame.Rect,
    size: int,
    color: Color,
    align: str = "center",
    margin: int = 10,
) -> pygame.Rect:
    rendered = font(size).render(text, True, color)
    target = rendered.get_rect(centery=rect.centery)
    if align == "center":
        target.centerx = rect.centerx
    elif align == "left":
        target.left = rect.left + margin
    else:
        target.right = rect.right - margin
    surface.blit(rendered, target)
    return target


class Label:
    def __init__(
        self,
        rect: tuple[int, int, int, int],
        text: str,
        size: int,
        color: Color,
        background: Color | None = None,
        align: str = "center",
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.text = text
        self.size = size
        self.color = color
        self.background = background
        self.align = align

    def draw(self, surface: pygame.Surface) -> None:
        if self.background is not None:
            pygame.draw.rect(surface, self.background, self.rect)
        if self.text:
            blit_text(surface, self.text, self.rect, self.size, self.color, self.align)


class TextInput:
    """One-line input box with a blinking cursor."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        size: int,
        color: Color,
        background: Color,
        align: str = "left",
        max_length: int = 2000,
        placeholder: str = "",
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.size = size
        self.color = color
        self.background = background
        self.align = align
        self.placeholder = placeholder
        self.buffer = TextBuffer(max_length=max_length)
        self.focused = False

    def handle_key(self, event: pygame.event.Event) -> bool:
        """Apply a KEYDOWN/TEXTINPUT event; return True when Enter was pressed."""
        if event.type == pygame.TEXTINPUT:
            self.buffer.insert(event.text)
            return False
        actions = {
            pygame.K_BACKSPACE: self.buffer.backspace,
            pygame.K_DELETE: self.buffer.delete,
            pygame.K_LEFT: self.buffer.left,
            pygame.K_RIGHT: self.buffer.right,
            pygame.K_HOME: self.buffer.home,
            pygame.K_END: self.buffer.end,
        }
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return True
        if event.key in actions:
            actions[event.key]()
        return False

    def draw(self, surface: pygame.Surface, cursor_visible: bool) -> None:
        pygame.draw.rect(surface, self.background, self.rect)
        if self.focused:
            pygame.draw.rect(surface, DARK_GREEN, self.rect, 2)
        text_font = font(self.size)
        width = self.rect.width - 25
        text, cursor = self.buffer.text, self.buffer.cursor
        start = visible_slice(text, cursor, lambda s: text_font.size(s)[0], width)
        shown = text[start:]
        while shown and text_font.size(shown)[0] > width:
            shown = shown[:-1]
        if not text and not self.focused and self.placeholder:
            blit_text(surface, self.placeholder, self.rect, self.size, GREY, self.align)
            return
        target = blit_text(surface, shown, self.rect, self.size, self.color, self.align)
        if self.focused and cursor_visible:
            x = target.left + text_font.size(text[start:cursor])[0] + 1
            height = text_font.get_height()
            pygame.draw.rect(surface, self.color, (x, self.rect.centery - height // 2, 2, height))


class ImageButton:
    def __init__(self, rect: tuple[int, int, int, int], image: str, pressed_image: str) -> None:
        self.rect = pygame.Rect(rect)
        self.image = load_image(image, self.rect.size)
        self.pressed_image = load_image(pressed_image, self.rect.size)
        self.pressed = False

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.pressed_image if self.pressed else self.image, self.rect)


class ScrollArea:
    """Clamped vertical scroll offset."""

    def __init__(self, rect: tuple[int, int, int, int], step: int = 40) -> None:
        self.rect = pygame.Rect(rect)
        self.offset = 0
        self.step = step

    def scroll(self, wheel: int, content_height: int) -> None:
        limit = max(0, content_height - self.rect.height)
        self.offset = min(max(self.offset + wheel * self.step, 0), limit)
