"""Classify shell-command requests before any future command execution."""

from __future__ import annotations

import shlex
from dataclasses import dataclass

BLOCKED_PROGRAMS = {
    "sudo", "su", "rm", "del", "erase", "rmdir", "rd", "format", "diskpart",
    "shutdown", "reboot", "poweroff", "halt", "mkfs", "dd", "fdisk", "parted",
    "wipefs", "chown", "takeown", "bcdedit", "reg", "regedit", "taskkill",
    "stop-computer", "remove-item", "clear-disk", "format-volume",
}
SHELL_OPERATORS = {";", "&&", "||", "|", ">", ">>", "<", "2>", "2>>", "&"}
SAFE_BUILD_COMMANDS = {
    ("cargo", "check"), ("cargo", "test"), ("cargo", "build"),
    ("npm", "run", "build"), ("npm", "run", "test"),
    ("pnpm", "run", "build"), ("pnpm", "run", "test"),
    ("yarn", "build"), ("yarn", "test"),
    ("gradle", "build"), ("gradle", "test"), ("gradle", "assemble"),
    ("./gradlew", "build"), ("./gradlew", "test"), ("./gradlew", "assemble"),
    ("python", "-m", "pytest"), ("python3", "-m", "pytest"),
    ("dotnet", "build"), ("dotnet", "test"),
    ("go", "test"), ("go", "build"),
}


@dataclass(frozen=True)
class CommandDecision:
    allowed: bool
    requires_confirmation: bool
    reason: str


def assess_command(command: str) -> CommandDecision:
    raw = command.strip()
    if not raw:
        return CommandDecision(False, False, "Empty command.")
    if any(token in raw for token in ("\n", "\r", "\x00", chr(96), "$(", "$" + "{")):
        return CommandDecision(False, False, "Shell expansion or multiline command is not allowed.")
    try:
        parts = shlex.split(raw, posix=True)
    except ValueError:
        return CommandDecision(False, False, "Command could not be parsed safely.")
    if not parts:
        return CommandDecision(False, False, "Empty command.")
    if any(part in SHELL_OPERATORS for part in parts) or any(op in raw for op in ("&&", "||", ">>", "|", ";")):
        return CommandDecision(False, False, "Pipes, redirection and command chaining are blocked.")
    program = parts[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if program.endswith(".exe"):
        program = program[:-4]
    if program in BLOCKED_PROGRAMS:
        return CommandDecision(False, False, f"Blocked potentially destructive command: {program}")
    if program in {"powershell", "pwsh", "cmd", "sh", "bash", "zsh"} and any(
        flag.lower() in {"-c", "/c", "-command", "-encodedcommand"} for flag in parts[1:]
    ):
        return CommandDecision(False, False, "Shell command execution is disabled.")
    normalized = tuple(part.lower() for part in parts)
    if normalized[:3] in SAFE_BUILD_COMMANDS or normalized[:2] in SAFE_BUILD_COMMANDS:
        return CommandDecision(True, True, "Recognized build/test command; explicit user confirmation would be required.")
    return CommandDecision(False, True, "Unknown commands are not executed by DefCode 0.1.5.")
