"""questionary + rich helpers. ctrl-c just raises KeyboardInterrupt, cli.main deals with it"""
from __future__ import annotations

from typing import TypeVar

import questionary
from rich.console import Console

console = Console(highlight=False)
T = TypeVar("T")


def say(msg: str) -> None:
    console.print(msg)


def select(msg: str, choices: list[tuple[str, T]]) -> T:
    opts = [questionary.Choice(title, value=value) for title, value in choices]
    return questionary.select(msg, choices=opts).unsafe_ask()


def confirm(msg: str, default: bool = True) -> bool:
    return questionary.confirm(msg, default=default).unsafe_ask()


def text(msg: str, validate=None) -> str:
    return questionary.text(msg, validate=validate).unsafe_ask().strip()
