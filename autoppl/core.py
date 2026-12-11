"""Platform-independent, single-owner observation project state machine."""
from __future__ import annotations

import json
import math
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

CATEGORIES = ("生活玩法", "友邻交往", "限定活动", "社交行为", "星球建设")
DAILY = ("circles", "percent", "reward_display", "categories", "achi_state")
PAGES = {"world", "footprints", "daily", "behaviors", "achi", "bag", "item", "unknown"}


@dataclass
class Gesture:
    kind: str
    target: str
    duration: float = 0.1
    path: list = field(default_factory=list)
    release_effect: str = "none"

    def validate(self, supported):
        if self.kind not in supported:
            raise ValueError("unsupported gesture")
        if not self.target or not math.isfinite(self.duration) or not 0 < self.duration <= 5:
            raise ValueError("invalid target or duration")
        if self.release_effect not in {"none", "submit", "unknown"}:
            raise ValueError("invalid release effect")
        if self.kind == "drag":
            if len(self.path) < 2:
                raise ValueError("drag needs a path")
            for point in self.path:
                if len(point) != 2 or any(not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in point):
                    raise ValueError("path must use normalized coordinates")


@dataclass
class Observation:
    id: str
    session: str
    page: str
    at: float
    epoch: int = 0
    fields: dict = field(default_factory=dict)
    controls: list[str] = field(default_factory=list)
    evidence: str = "synthetic"
    reference: str = ""

    def validate(self):
        if not self.id or not self.session or self.page not in PAGES:
            raise ValueError("invalid observation identity/page")
        if not math.isfinite(self.at) or self.epoch < 0:
            raise ValueError("invalid observation time/epoch")
        if self.evidence not in {"synthetic", "document_annotation", "live_annotation"}:
            raise ValueError("invalid evidence type")
        if not isinstance(self.fields, dict) or not isinstance(self.controls, list) or any(not isinstance(c, str) for c in self.controls):
            raise ValueError("invalid observation payload")
        if self.evidence != "synthetic" and not self.reference:
            raise ValueError("annotation needs source reference")


@dataclass
class Project:
    project: str
    session: str
    item: str = ""
    mode: str = "replay"
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "running"
    epoch: int = 0
    data: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    seen: list = field(default_factory=list)
    events: list = field(default_factory=list)
    pending: dict | None = None
    sequence: int = 0
    started: float = 0
    last_at: float = 0
    returned: bool = False
    read_done: bool = False
    reason: str = ""

    def __post_init__(self):
        if self.project not in {"M24", "M37", "M39"} or self.mode not in {"replay", "mirror-assisted"}:
            raise ValueError("invalid project/mode")
        if not self.session or (self.project == "M24" and not self.item):
            raise ValueError("session and target item required")

    def event(self, kind, **payload):
        self.events.append(dict(kind=kind, **payload))

    def finish(self, status, reason):
        self.status, self.reason = status, reason
        self.event("finished", status=status, reason=reason)
        return None

    def control(self, operation):
        if operation == "stop":
            self.event("release_requested", actual_input_sent=False)
            self.pending = None
            return self.finish("stopped", "user_stop")
        if operation == "pause" and self.status == "running":
            self.status = "paused"
            self.event("release_requested", actual_input_sent=False)
        elif operation == "resume" and self.status == "paused":
            self.epoch += 1
            self.pending = None
            self.data.clear()
            self.sources.clear()
            self.read_done = False
            self.status = "running"
            self.event("resumed", epoch=self.epoch)
        else:
            if operation != "stop":
                raise ValueError("invalid control transition")

    def remember(self, obs, key, value):
        self.data[key] = value
        self.sources[key] = dict(observation=obs.id, reference=obs.reference, evidence=obs.evidence)

    def advance(self, obs: Observation, now: float):
        obs.validate()
        if self.status != "running":
            return None
        if obs.session != self.session or obs.epoch != self.epoch:
            return self.finish("blocked", "session_or_epoch_mismatch")
        if now < obs.at or now - obs.at > 10 or (self.seen and obs.at < self.last_at):
            return self.finish("blocked", "stale_observation")
        if not self.seen:
            self.started = now
        if now - self.started > 120:
            return self.finish("partial", "run_deadline")
        if obs.id in self.seen:
            return None
        self.seen.append(obs.id)
        self.last_at = obs.at
        self.event("observation", **asdict(obs))
        if self.pending:
            if obs.page == self.pending["from_page"] and obs.fields == self.pending["from_fields"] and obs.controls == self.pending["from_controls"]:
                if now - self.pending["at"] > 10:
                    return self.finish("partial", "transition_timeout")
                return None
            self.pending = None
        if obs.page == "unknown":
            return self.finish("blocked", "unknown_page")

        target = None
        if self.project == "M37" and not self.read_done:
            if obs.page == "world": target = "open_footprints"
            elif obs.page == "footprints": target = "daily_tab"
            elif obs.page == "daily":
                for key in DAILY[:3]:
                    value = obs.fields.get(key)
                    if value is not None:
                        if key in {"circles", "percent"}:
                            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or (key == "percent" and value > 100):
                                return self.finish("blocked", "invalid_daily_value")
                        self.remember(obs, key, value)
                target = "open_behavior_status"
            elif obs.page == "behaviors":
                cats = obs.fields.get("categories", {})
                if not isinstance(cats, dict):
                    return self.finish("blocked", "invalid_categories")
                if cats:
                    merged = dict(self.data.get("categories", {}))
                    merged.update({k: v for k, v in cats.items() if k in CATEGORIES and isinstance(v, str)})
                    self.data["categories"] = merged
                    for category, value in cats.items():
                        if category in CATEGORIES and isinstance(value, str):
                            self.sources["categories:" + category] = dict(observation=obs.id, reference=obs.reference, evidence=obs.evidence)
                target = "achi_tab" if set(self.data.get("categories", {})) == set(CATEGORIES) else "next_behavior"
            elif obs.page == "achi":
                if obs.fields.get("achi_state"):
                    self.remember(obs, "achi_state", obs.fields["achi_state"])
                self.read_done = True
            else:
                return self.finish("blocked", "unexpected_page")
        elif self.project == "M24" and not self.read_done:
            if obs.page == "world": target = "open_bag"
            elif obs.page == "bag": target = "item:" + self.item
            elif obs.page == "item":
                if obs.fields.get("name") != self.item or obs.fields.get("ambiguous", False):
                    return self.finish("blocked", "ambiguous_item")
                for key in ("name", "category", "quality", "quantity", "restore_energy", "operations"):
                    self.remember(obs, key, obs.fields.get(key))
                self.read_done = True
            else:
                return self.finish("blocked", "unexpected_page")
        else:
            self.read_done = True

        if self.read_done:
            if obs.page == "world" and obs.fields.get("idle") is True:
                self.returned = True
                complete = self.project != "M37" or all(self.data.get(k) is not None for k in DAILY)
                return self.finish("completed" if complete else "partial", "returned_to_world")
            if obs.page not in {"item", "bag", "daily", "footprints", "achi", "behaviors"}:
                return self.finish("blocked", "return_state_unknown")
            target = "close"
        if target not in obs.controls:
            return self.finish("partial", "missing_or_ambiguous_control:" + str(target))
        if obs.controls.count(target) != 1:
            return self.finish("blocked", "duplicate_control")
        if self.sequence >= 30:
            return self.finish("partial", "action_budget")
        self.sequence += 1
        gesture = Gesture("click", target)
        gesture.validate({"click"})
        action_id = "A26" if target == "close" else "A19" if target.startswith("open_") else "A22" if target.startswith("item:") else "A20"
        request = dict(id=f"{self.id}:{self.sequence}", action=action_id, gesture=asdict(gesture),
                       observation=obs.id, epoch=self.epoch, at=now, from_page=obs.page,
                       mode=self.mode, actual_input_sent=False, from_fields=obs.fields, from_controls=obs.controls)
        self.pending = request
        self.event("action_requested", **request)
        return request

    def report(self):
        return dict(version="0.1.0", platform="iphone-mirroring", mode=self.mode,
                    run_id=self.id, project=self.project, status=self.status, reason=self.reason,
                    data=self.data, sources=self.sources, returned_to_world=self.returned,
                    daily_completed=None, rewards_claimed=None, game_verified=False,
                    actual_input_sent=False, events=self.events)


def save_new(path: Path, data):
    """Publish a fully written report with exclusive creation and readback."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".report-", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
        if json.loads(path.read_text(encoding="utf-8")) != data:
            raise OSError("report readback mismatch")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def replay(scenario, output):
    if scenario.get("schema_version") != 1:
        raise ValueError("unsupported scenario schema")
    project = Project(scenario["project"], scenario["session"], scenario.get("item", ""))
    for step in scenario["steps"]:
        obs = Observation(**step["observation"])
        requested = project.advance(obs, step.get("now", obs.at))
        expected = step.get("expect_action")
        actual = requested["gesture"]["target"] if requested else None
        if expected != actual:
            project.finish("failed", f"scenario_action_mismatch:{expected}:{actual}")
            break
        if project.status != "running":
            break
    if project.status == "running":
        project.finish("partial", "observation_source_exhausted")
    report = project.report()
    save_new(Path(output) / project.id / "report.json", report)
    return report
