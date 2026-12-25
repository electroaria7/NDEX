"""Portable Frame layout documents. Master photos are referenced, never copied."""
from dataclasses import dataclass, field, replace
import json
import os
from pathlib import Path

from ndex_common.jsonio import write_json_atomic
from ndex_frame.core.models import FramePreset, ImageOverride, OutputProfile
from ndex_frame.services import presets


@dataclass
class Project:
    paths: list[Path]
    selected: Path
    frame: FramePreset
    output: OutputProfile
    directory: Path | None
    overrides: dict[Path, ImageOverride]
    handoff: str
    # Where each photo was, seen from the project file. Empty for another drive.
    relative: list[str] = field(default_factory=list)

    def matches(self, source, handoff):
        if handoff is not None:
            return self.handoff == str(handoff)
        return not self.handoff and source == self.paths[0].parent

    def missing(self):
        return [p for p in self.paths if not p.is_file()]

    def _moved(self, found):
        """The same layout with some photos at new paths. Never merges two photos."""
        taken = set(self.paths) - set(found)
        moves = {}
        for old, new in found.items():
            if new not in taken:
                taken.add(new)
                moves[old] = new
        if not moves:
            return self
        paths = [moves.get(p, p) for p in self.paths]
        return replace(
            self, paths=paths, selected=moves.get(self.selected, self.selected),
            overrides={moves.get(p, p): replace(v, source_path=moves.get(p, p)) for p, v in self.overrides.items()},
            relative=[""] * len(paths))

    def located(self, folder):
        """Follow a project file that moved with its photos, as on a renamed drive."""
        found = {}
        for path, tail in zip(self.paths, self.relative):
            if tail and not path.is_file() and (Path(folder) / tail).is_file():
                found[path] = (Path(folder) / tail).resolve()
        return self._moved(found)

    def relocated(self, folder):
        """Look for missing photos under a folder the user chose: by sub-path, then by name."""
        folder = Path(folder)
        try:
            root = Path(os.path.commonpath([p.parent for p in self.paths]))
        except ValueError:  # photos from several drives
            root = None
        found = {}
        for path in self.missing():
            options = [folder / path.name]
            if root is not None:
                options.insert(0, folder / path.relative_to(root))
            # Spelled as the importer spells its photos, or the layout would not match them:
            # a mapped drive, a junction or a short name resolves to another path.
            match = next((r for r in (c.resolve() for c in options if c.is_file()) if r not in found.values()), None)
            if match is not None:
                found[path] = match
        return self._moved(found)

    def without(self, absent):
        """Leave out photos that could not be found. None if nothing remains."""
        absent = set(absent)
        paths = [p for p in self.paths if p not in absent]
        if not paths:
            return None
        return replace(
            self, paths=paths, selected=self.selected if self.selected in paths else paths[0],
            overrides={p: v for p, v in self.overrides.items() if p not in absent},
            relative=[t for p, t in zip(self.paths, self.relative or [""] * len(self.paths)) if p not in absent])

    def apply(self, state, sources):
        indexed = {s.path: s for s in sources}
        ready = self.without(set(self.paths) - set(indexed))
        if ready is None or set(indexed) - set(self.paths):
            return False
        state.replace_sources([indexed[p] for p in ready.paths])
        state.selected_path = ready.selected
        state.working_frame = self.frame
        state.output_profile = self.output
        state.output_directory = self.directory
        state.overrides = ready.overrides.copy()
        return True


def _beside(path, base):
    try:
        return Path(os.path.relpath(path, base)).as_posix()
    except ValueError:  # another drive
        return ""


def save(path, state, *, handoff=None):
    if not state.sources:
        raise ValueError("Empty project")
    base = Path(path).resolve().parent
    write_json_atomic(path, {
        "kind": "ndex.frame.project", "version": 1,
        "frame": presets._frame_to_dict(state.working_frame),
        "output": presets._output_to_dict(state.output_profile),
        "directory": str(state.output_directory or ""),
        "handoff": str(handoff or ""),
        "selected": str(state.selected_path or state.sources[0].path),
        "sources": [str(s.path) for s in state.sources],
        "relative": [_beside(s.path, base) for s in state.sources],
        "overrides": {str(k): [v.photo_scale, v.x, v.y] for k, v in state.overrides.items()},
    })


def load(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("kind") != "ndex.frame.project" or data.get("version") != 1:
        raise ValueError("Invalid Frame project")
    paths = [Path(s) for s in data["sources"]]
    selected = Path(data["selected"])
    directory = Path(data["directory"]) if data["directory"] else None
    if (selected not in paths or len(set(paths)) != len(paths) or
            any(not p.is_absolute() for p in paths) or (directory and not directory.is_absolute())):
        raise ValueError("Invalid project paths")
    overrides = {}
    allowed = set(paths)
    for key, values in data["overrides"].items():
        p = Path(key)
        scale, x, y = values
        if p not in allowed or not (-1 <= x <= 1 and -1 <= y <= 1):
            raise ValueError("Invalid photo position")
        overrides[p] = ImageOverride(p, scale, x, y)
    relative = data.get("relative", [])
    # Projects from 0.9.10 have no relative paths. A sibling path may not climb out with a drive or root.
    if (not isinstance(relative, list) or len(relative) != len(paths)
            or any(not isinstance(t, str) or Path(t).is_absolute() for t in relative)):
        relative = [""] * len(paths)
    return Project(paths, selected, presets._frame_from_dict(data["frame"], False, path),
                   presets._output_from_dict(data["output"], False, path), directory, overrides,
                   data.get("handoff", ""), relative)
