import pytest

from cryptomessage.ui.textedit import TextBuffer, Viewport, visible_slice, wrap_text


def test_text_buffer_editing():
    buf = TextBuffer(max_length=10)
    buf.insert("helo")
    buf.left()
    buf.insert("l")
    assert (buf.text, buf.cursor) == ("hello", 4)
    buf.home()
    buf.delete()
    buf.end()
    buf.backspace()
    assert (buf.text, buf.cursor) == ("ell", 3)
    buf.insert("\x00\nabcdefghij")
    assert buf.text == "ellabcdefg"
    buf.right()
    assert buf.cursor == 10
    assert buf.clear() == "ellabcdefg"
    assert (buf.text, buf.cursor) == ("", 0)
    buf.backspace()
    buf.left()
    assert buf.cursor == 0


def measure(text: str) -> int:
    return len(text) * 10


def test_wrap_text_words_and_long_words():
    assert wrap_text("hello world", measure, 200) == ["hello world"]
    assert wrap_text("hello world foo", measure, 100) == ["hello", "world foo"]
    assert wrap_text("abcdefghij", measure, 40) == ["abcd", "efgh", "ij"]
    assert wrap_text("", measure, 40) == [""]


def test_visible_slice_keeps_cursor_in_view():
    assert visible_slice("abcdef", 6, measure, 100) == 0
    assert visible_slice("abcdefghijkl", 12, measure, 50) == 7
    assert visible_slice("abcdefghijkl", 2, measure, 50) == 0


@pytest.mark.parametrize(
    ("window", "expected"),
    [((1920, 1080), (1.0, 0, 0)), ((960, 540), (0.5, 0, 0)), ((1000, 1080), (1000 / 1920, 0, 259))],
)
def test_viewport_fit(window, expected):
    viewport = Viewport.fit((1920, 1080), window)
    assert (viewport.scale, viewport.offset_x, viewport.offset_y) == pytest.approx(expected, abs=1)


def test_viewport_maps_window_to_canvas():
    viewport = Viewport.fit((1920, 1080), (960, 640))
    assert viewport.to_canvas((480, 320)) == (960, 540)
