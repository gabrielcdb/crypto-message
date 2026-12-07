"""Drive the real pygame UI headlessly (SDL dummy video driver)."""

import time

import pygame
import pytest

from cryptomessage.__main__ import main
from cryptomessage.client import ChatSession
from cryptomessage.keystore import KeyStore
from cryptomessage.ui.app import App
from cryptomessage.ui.screens import ChatScreen, LoginScreen


def type_text(text):
    return [
        pygame.event.Event(pygame.TEXTINPUT, text=text),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="\r"),
    ]


def click(app, canvas_pos):
    viewport = app.viewport
    pos = (
        round(viewport.offset_x + canvas_pos[0] * viewport.scale),
        round(viewport.offset_y + canvas_pos[1] * viewport.scale),
    )
    return [
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1),
        pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1),
    ]


def run_until(app, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.step([])
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("condition not reached")


@pytest.fixture
def app(storage, tmp_path):
    application = App(storage, KeyStore(tmp_path / "alice"), poll_interval=0.05)
    yield application
    if pygame.get_init():
        application.close()


def test_login_add_contact_and_send_message(app, storage, keystore_factory, tmp_path):
    bob = ChatSession.login(storage, keystore_factory("bob"), "bob")
    assert isinstance(app.screen, LoginScreen)

    app.step(type_text("alice"))
    assert isinstance(app.screen, ChatScreen)

    app.step(click(app, (200, 140)) + type_text("bob"))
    run_until(app, lambda: app.screen.worker.snapshot().contacts == ("bob",))

    app.step(click(app, (100, 225)))
    run_until(app, lambda: app.screen.worker.snapshot().peer == "bob")
    assert app.screen.message_input.focused

    app.step(type_text("hello from the UI"))
    run_until(app, lambda: [m.text for m in bob.conversation("alice")] == ["hello from the UI"])

    bob.send("alice", "hi alice, got it")
    run_until(app, lambda: len(app.screen.worker.snapshot().messages) == 2)

    app.save_screenshot(tmp_path / "shot.png")
    assert (tmp_path / "shot.png").stat().st_size > 0

    app.step([pygame.event.Event(pygame.QUIT)])
    assert not app.running


def test_login_error_is_displayed(app, storage, keystore_factory):
    ChatSession.login(storage, keystore_factory("someone"), "taken")
    app.step(type_text("taken"))
    assert isinstance(app.screen, LoginScreen)
    assert "taken" in app.screen.status.text
    app.step(type_text("bad name"))  # the space is rejected by validation
    assert isinstance(app.screen, LoginScreen)


def test_send_button_without_contact_shows_hint(app):
    app.step(type_text("carol"))
    app.step([*click(app, (700, 940)), pygame.event.Event(pygame.TEXTINPUT, text="hi")])
    app.step(click(app, (1550, 940)))
    assert "Select a contact" in app.screen.status.text


def test_scroll_and_resize_do_not_crash(app):
    app.step(type_text("dave"))
    app.step(
        [
            pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1, pos=(600, 400)),
            pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1, pos=(50, 400)),
            pygame.event.Event(pygame.VIDEORESIZE, w=800, h=600, size=(800, 600)),
        ]
    )


def test_cli_runs_a_few_frames(tmp_path):
    assert main(["--backend", "memory", "--frames", "3", "--data-dir", str(tmp_path)]) == 0


def test_cli_without_configuration_fails_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CRYPTOMESSAGE_FIREBASE_URL", raising=False)
    assert main(["--data-dir", str(tmp_path)]) == 2
    assert "CRYPTOMESSAGE_FIREBASE_URL" in capsys.readouterr().err
