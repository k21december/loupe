"""Save what Friday could read off a board in photos to <project>/map.json, which the dashboard draws."""
import json
import os
import re
import shutil
import uuid
from pathlib import Path

SURE = 0.9
PHOTO = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


def _component(item, folder, copied):
    ref = str(item.get("ref", "")).strip()[:12]
    confidence = item.get("confidence")
    if not ref or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("every part needs a ref and a confidence from 0 to 1")
    pins = {str(k)[:8]: str(v)[:32] for k, v in (item.get("pins") or {}).items() if str(v).strip()}
    out = {"ref": ref, "type": str(item.get("type", ""))[:32], "value": str(item.get("value", ""))[:32],
           "confidence": float(confidence), "pins": pins}
    photo = str(item.get("photo") or "")
    if photo:
        if photo not in copied:
            source = Path(photo).expanduser()
            if source.suffix.lower() not in PHOTO or not source.is_file():
                raise ValueError(f"'{photo}' is not a photo I can open")
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", source.name)
            target = folder / "photos" / f"map-{uuid.uuid4().hex[:8]}-{name}"
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(source, target)
            copied[photo] = f"photos/{target.name}"
        out["photo"] = copied[photo]
    box = item.get("box")
    if box is not None:
        if not (isinstance(box, list) and len(box) == 4
                and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in box)):
            raise ValueError("box is [x, y, width, height], each from 0 to 1 of the photo")
        out["box"] = box
    return out


def save(folder, components, highlight=""):
    """Add or update parts by ref. Returns the refs that still need a closer look."""
    folder = Path(folder)
    path = folder / "map.json"
    parts = {}
    if path.exists():
        parts = {c["ref"]: c for c in json.loads(path.read_text(encoding="utf-8"))["components"]}
    copied = {}
    new = [_component(c, folder, copied) for c in components]
    parts.update({c["ref"]: c for c in new})
    tmp = folder / "map.json.tmp"
    tmp.write_text(json.dumps({"highlight": str(highlight)[:12], "components": list(parts.values())}, indent=2),
                   encoding="utf-8")
    os.replace(tmp, path)
    return [c["ref"] for c in new if c["confidence"] < SURE]
