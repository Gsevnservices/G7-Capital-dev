"""MUSIC: pick one of the shop owner's own tracks and find its beats. Nothing is downloaded."""
import json
import zlib
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "music"


def pick(category, key, folder=FOLDER):
    """The track for this shop category, or None. The same product always gets the same track."""
    index = folder / "index.json"
    if not index.exists():
        return None
    tracks = []
    for t in json.loads(index.read_text(encoding="utf-8")).get("tracks", []):
        if t.get("categories") and category not in t["categories"]:
            continue
        if (folder / t["file"]).is_file():
            tracks.append(t)
        else:
            print(f"  note: music/index.json lists {t['file']}, but it is not in the music folder")
    if not tracks:
        return None
    t = tracks[zlib.crc32(key.encode()) % len(tracks)]
    return {"path": folder / t["file"], "start": float(t.get("start", 0))}


@lru_cache(None)
def beats(path, start=0.0, seconds=16.0):
    """Beat times in seconds, counted from `start`."""
    import librosa                                  # slow to load, so only when there is music
    sound, rate = librosa.load(path, sr=22050, offset=start, duration=seconds)
    if len(sound) < rate:
        raise ValueError(f"{Path(path).name} has less than a second of sound after {start}s")
    _, times = librosa.beat.beat_track(y=sound, sr=rate, units="time")
    return tuple(round(float(t), 3) for t in times)
