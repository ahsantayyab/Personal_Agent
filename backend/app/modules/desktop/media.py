"""Control playback and volume with Windows media keys.

Same as pressing the keyboard's volume / play-pause keys, so it works for YouTube in the
browser, Spotify, VLC... No extra packages; Windows only.
"""

import sys
import time
from typing import Literal

MediaKey = Literal["volume_up", "volume_down", "mute", "play_pause", "next", "previous"]

_VK = {
    "volume_mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
    "next": 0xB0,
    "previous": 0xB1,
    "play_pause": 0xB3,
}
_KEYEVENTF_KEYUP = 0x0002
# Each volume key press changes the Windows volume by 2%.
VOLUME_STEP_PERCENT = 2


def press_media_key(key: MediaKey, times: int = 1) -> None:
    if sys.platform != "win32":
        raise RuntimeError("Media keys are only supported on Windows")
    import ctypes

    vk = _VK["volume_mute" if key == "mute" else key]
    user32 = ctypes.windll.user32
    for _ in range(max(1, min(times, 60))):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, _KEYEVENTF_KEYUP, 0)
        time.sleep(0.01)
