"""
audio_player.py — WAV 音频播放

复刻自竞品 kaibo.exe 的音频警报系统。
使用 winsound 播放 WAV 文件（Windows 平台）。
"""

import threading
import time
from pathlib import Path
from typing import Optional

try:
    import winsound
except ImportError:
    winsound = None


class AudioPlayer:
    """WAV 音频播放器 — 用于警报提示音。"""

    def __init__(self):
        self._playing = False
        self._thread: Optional[threading.Thread] = None

    def play(self, file_path: str, block: bool = False) -> bool:
        """播放 WAV 文件。"""
        if winsound is None:
            print(f"[AudioPlayer] winsound 不可用")
            return False
        path = Path(file_path)
        if not path.exists():
            print(f"[AudioPlayer] 文件不存在: {file_path}")
            return False
        if block:
            try:
                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_NOSTOP)
                return True
            except Exception as e:
                print(f"[AudioPlayer] 播放失败: {e}")
                return False
        else:
            self._thread = threading.Thread(
                target=self._play_sync, args=(str(path),), daemon=True)
            self._thread.start()
            return True

    def _play_sync(self, path: str):
        """同步播放（在后台线程中）。"""
        self._playing = True
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME)
        except Exception as e:
            print(f"[AudioPlayer] 播放失败: {e}")
        finally:
            self._playing = False

    def stop(self):
        """停止播放。"""
        if winsound:
            winsound.PlaySound(None, winsound.SND_PURGE)
        self._playing = False

    def alert(self, wav_path: str, repeat: int = 1, interval: float = 0.5):
        """重复播放警报音。"""
        for _ in range(repeat):
            self.play(wav_path, block=True)
            time.sleep(interval)
