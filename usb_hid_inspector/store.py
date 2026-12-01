"""On-disk device database: one folder per device, files only rewritten when something new is found."""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from typing import Dict, List, Optional, Tuple

from . import report


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:40] or "device"


class Store:
    def __init__(self, data_dir: str):
        self.root = os.path.abspath(os.path.expanduser(data_dir))
        self.devices = os.path.join(self.root, "devices")
        self.logs = os.path.join(self.root, "logs")
        os.makedirs(self.devices, exist_ok=True)
        os.makedirs(self.logs, exist_ok=True)
        self.index_path = os.path.join(self.root, "index.json")
        self.index: Dict[str, dict] = self._load(self.index_path) or {}

    @staticmethod
    def _load(path: str) -> Optional[dict]:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    @staticmethod
    def _write(path: str, text: str):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)

    def _save_index(self):
        self._write(self.index_path, json.dumps(self.index, indent=2, sort_keys=True))

    # ------------------------------------------------------------------
    def lookup(self, key: str) -> Optional[dict]:
        return self.index.get(key)

    def lookup_fingerprint(self, fp: str) -> Optional[Tuple[str, dict]]:
        for k, v in self.index.items():
            if fp in v.get("fingerprints", []):
                return k, v
        return None

    def folder_for(self, key: str, name: str) -> str:
        entry = self.index.get(key)
        if entry:
            return os.path.join(self.devices, entry["folder"])
        vid_pid = "_".join(key.split("_")[:2])
        folder = f"{vid_pid}_{_safe(name)}"
        if key.split("_")[2] != "noserial":
            folder += "_" + _safe(key.split("_")[2])[-8:]
        return os.path.join(self.devices, folder)

    def load_record(self, key: str) -> Optional[dict]:
        entry = self.index.get(key)
        if not entry:
            return None
        return self._load(os.path.join(self.devices, entry["folder"], "capabilities.json"))

    def mark_seen(self, key: str, name: str, fingerprint: str):
        e = self.index.get(key)
        if e is None:
            return
        e["last_seen"] = report.now_str()
        e["times_seen"] = e.get("times_seen", 0) + 1
        e["name"] = name
        fps = e.setdefault("fingerprints", [])
        if fingerprint not in fps:
            fps.append(fingerprint)
        self._save_index()

    def save(self, rec: dict) -> Tuple[bool, List[str], str]:
        """Merge with stored record. Returns (files_written, new_capability_texts, folder)."""
        key = rec["key"]
        old = self.load_record(key)
        folder = self.folder_for(key, rec["name"])
        if old is None:
            rec["first_seen"] = report.now_str()
            merged, new_caps = rec, list(rec["capabilities"].values())
        else:
            new_keys = sorted(set(rec["capabilities"]) - set(old.get("capabilities", {})))
            new_caps = [rec["capabilities"][k] for k in new_keys]
            if not new_keys:
                return False, [], folder
            merged = report.merge_records(old, rec)
            self._archive(folder)
        merged["updated"] = report.now_str()
        os.makedirs(folder, exist_ok=True)
        base = _safe(rec["name"])
        self._write(os.path.join(folder, "capabilities.json"), json.dumps(merged, indent=1, default=list))
        self._write(os.path.join(folder, f"{base}_summary.txt"), report.summary_text(merged))
        self._write(os.path.join(folder, f"{base}_hid_descriptor.h"), report.arduino_header(merged))
        e = self.index.setdefault(key, {"folder": os.path.basename(folder),
                                        "first_seen": merged["first_seen"], "times_seen": 1,
                                        "last_seen": report.now_str(), "fingerprints": []})
        e["name"] = rec["name"]
        e["last_update"] = merged["updated"]
        e["capability_count"] = len(merged["capabilities"])
        if rec["snapshot"]["fingerprint"] not in e["fingerprints"]:
            e["fingerprints"].append(rec["snapshot"]["fingerprint"])
        self._save_index()
        return True, new_caps, folder

    def _archive(self, folder: str):
        if not os.path.isdir(folder):
            return
        dest = os.path.join(folder, "history", time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(dest, exist_ok=True)
        for f in os.listdir(folder):
            p = os.path.join(folder, f)
            if os.path.isfile(p):
                shutil.copy2(p, dest)

    def log_path(self, rec_key: str) -> str:
        return os.path.join(self.logs, f"{time.strftime('%Y%m%d-%H%M%S')}_{rec_key}.log")
