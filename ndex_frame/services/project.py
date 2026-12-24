"""Portable Frame layout documents. Master photos are referenced, never copied."""
from dataclasses import dataclass
import json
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

    def matches(self, source, handoff):
        if handoff is not None:
            return self.handoff == str(handoff)
        return not self.handoff and source == self.paths[0].parent

    def apply(self, state, sources):
        indexed = {s.path: s for s in sources}
        if set(indexed) != set(self.paths):
            return False
        state.replace_sources([indexed[p] for p in self.paths])
        state.selected_path = self.selected
        state.working_frame = self.frame
        state.output_profile = self.output
        state.output_directory = self.directory
        state.overrides = self.overrides.copy()
        return True


def save(path, state, *, handoff=None):
    if not state.sources:
        raise ValueError("Empty project")
    write_json_atomic(path, {
        "kind": "ndex.frame.project", "version": 1,
        "frame": presets._frame_to_dict(state.working_frame),
        "output": presets._output_to_dict(state.output_profile),
        "directory": str(state.output_directory or ""),
        "handoff": str(handoff or ""),
        "selected": str(state.selected_path or state.sources[0].path),
        "sources": [str(s.path) for s in state.sources],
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
    return Project(paths, selected, presets._frame_from_dict(data["frame"], False, path),
                   presets._output_from_dict(data["output"], False, path), directory, overrides, data.get("handoff", ""))
