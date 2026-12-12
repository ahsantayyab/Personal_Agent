"""Windows toast notifications, sent by the backend so they work even when the browser is closed.

Uses the built-in Windows Runtime toast API through PowerShell (signed by Microsoft, so
Smart App Control allows it). The text is passed as base64-encoded JSON, so a task title
can never inject PowerShell code or XML.
"""

import base64
import json
import logging
import subprocess
import sys
from typing import Protocol

logger = logging.getLogger("alexa.notify")

# PowerShell's own app id: lets an unpackaged app show toasts without registration.
_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$data = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')) | ConvertFrom-Json
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$title = [Security.SecurityElement]::Escape($data.title)
$body = [Security.SecurityElement]::Escape($data.body)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>Alexa: $title</text><text>$body</text></binding></visual><audio src='ms-winsoundevent:Notification.Reminder'/></toast>")
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{app_id}').Show($toast)
"""


class Notifier(Protocol):
    def deliver(self, title: str, body: str) -> None: ...


class DesktopNotifier:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled and sys.platform == "win32"

    def deliver(self, title: str, body: str) -> None:
        if not self.enabled:
            return
        payload = base64.b64encode(
            json.dumps({"title": title[:200], "body": body[:500]}).encode("utf-8")
        ).decode("ascii")
        script = _SCRIPT.replace("{payload}", payload).replace("{app_id}", _APP_ID)
        try:
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-WindowStyle", "Hidden", "-Command", script],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            logger.warning("Could not show desktop notification")


class RecordingNotifier:
    """Test double."""

    def __init__(self) -> None:
        self.delivered: list[tuple[str, str]] = []

    def deliver(self, title: str, body: str) -> None:
        self.delivered.append((title, body))
