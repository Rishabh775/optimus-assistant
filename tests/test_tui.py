"""Headless tests for the Textual frontend (no real agent/model)."""
import asyncio

from textual.containers import VerticalScroll
from textual.widgets import Input, Markdown

from jarvis.tui import (ConfirmScreen, EventMessage, OptimusTUI, PinnedMessage,
                        UserMessage)


class FakeAgent:
    def __init__(self):
        self.history = [{"role": "system", "content": "s"}]
        self.confirm = None
        self.on_event = None
        self.calls = []

    def ask(self, text, max_steps=None, on_delta=None):
        self.calls.append(text)
        if self.on_event:
            self.on_event({"type": "route", "provider": "cloud",
                           "model": "fake", "reason": "test"})
            self.on_event({"type": "tool", "name": "shell_run",
                           "args": {"cmd": "ls"}})
        if on_delta:
            on_delta("Hello ")
            on_delta("**world**")
        return "Hello **world**"


class ConfirmingAgent(FakeAgent):
    def ask(self, text, max_steps=None, on_delta=None):
        self.approved = self.confirm("run a command", "shell_run",
                                     {"cmd": "ls"}, False)
        return f"approved={self.approved}"


def test_streams_answer_without_tool_activity():
    async def run():
        agent = FakeAgent()
        app = OptimusTUI(agent=agent)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            prompt = app.query_one("#prompt", Input)
            prompt.value = "hi there"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause(0.2)

            assert agent.calls == ["hi there"]
            assert len(app.query(UserMessage)) == 1
            assert len(app.query(EventMessage)) == 0
            markdown = app.query_one(Markdown)
            assert markdown._markdown == "Hello **world**"
            assert app._busy is False
            app.exit()

    asyncio.run(run())


def test_confirmation_dialog_approves_tool_call():
    async def run():
        agent = ConfirmingAgent()
        app = OptimusTUI(agent=agent)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            prompt = app.query_one("#prompt", Input)
            prompt.value = "do it"
            await pilot.press("enter")
            await pilot.pause(0.3)
            assert isinstance(app.screen, ConfirmScreen)
            await pilot.press("y")
            await pilot.pause(0.3)
            await app.workers.wait_for_complete()
            await pilot.pause(0.2)
            assert agent.approved is True
            app.exit()

    asyncio.run(run())


def test_voice_and_wake_commands():
    async def run():
        agent = FakeAgent()
        app = OptimusTUI(agent=agent)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app._handle_command("/voice on")
            assert app._voice_on is True
            app._handle_command("/voice off")
            assert app._voice_on is False

            calls = []
            app.action_toggle_wake = lambda: calls.append(1)
            app._handle_command("/wake on")
            app._wake_on = True          # toggle stub does not flip state
            app._handle_command("/wake off")
            assert calls == [1, 1]
    asyncio.run(run())


def test_wake_voice_turn_suppresses_double_speech():
    async def run():
        agent = FakeAgent()
        app = OptimusTUI(agent=agent)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            spoken = []
            app._speak = lambda text: spoken.append(text)
            app._begin_voice_turn("hello")
            app._finish_answer("answer from wake loop")
            assert spoken == []          # wake loop speaks it blocking itself
            app._finish_answer("typed answer")
            assert spoken == ["typed answer"]
    asyncio.run(run())


def test_sidebar_layout_and_toggles():
    async def run():
        app = OptimusTUI(agent=FakeAgent())
        async with app.run_test(size=(110, 30)) as pilot:
            await pilot.pause()
            assert app.query_one("#brand") is not None
            assert app.query_one("#btn-brief") is not None
            assert app.query_one("#btn-wake").label == "Wake: off"
            assert app.query_one("#btn-voice").label == "Voice: off"
            app._voice_on = True
            app._set_status()
            assert app.query_one("#btn-voice").label == "Voice: on"
            assert app.query_one("#status") is not None
    asyncio.run(run())


def test_pin_and_unpin_message():
    async def run():
        app = OptimusTUI(agent=FakeAgent())
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            assert not app.query_one("#pinned", VerticalScroll).display

            app._add_user("pin this please")
            app._add_assistant_text("**Important** answer")

            # pin the most recent message (the assistant answer)
            app._pin_last()
            await pilot.pause()
            pinned = app.query_one("#pinned", VerticalScroll)
            assert pinned.display
            assert len(app.query(PinnedMessage)) == 1
            assert len(app._pins) == 1

            # pinning the same message again is a no-op
            app._pin_last()
            assert len(app._pins) == 1

            # pin a user message too
            app._messages.append({"kind": "user", "text": "hello"})
            app._pin_last()
            assert len(app._pins) == 2

            # clear all pins
            app._unpin()
            await pilot.pause()
            assert not app.query_one("#pinned", VerticalScroll).display
            assert len(app.query(PinnedMessage)) == 0
            app.exit()
    asyncio.run(run())
