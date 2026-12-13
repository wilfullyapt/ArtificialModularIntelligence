"""Teacher — child lessons; progress keyed by speaker_id when claim present."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from ami.headspace import Headspace, ami_tool


class TeacherHeadspace(Headspace):
    """Educational organ. Caps/identity via Vox claim when wired; guest-safe defaults."""

    def _state_dir(self, speaker_id: str = "guest") -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (speaker_id or "guest"))
        p = self.filespace / "state" / safe
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _progress_path(self, speaker_id: str = "guest") -> Path:
        p = self._state_dir(speaker_id) / "progress.json"
        if not p.is_file():
            p.write_text(json.dumps({"lessons_done": [], "notes": []}, indent=2), encoding="utf-8")
        return p

    def _load_progress(self, speaker_id: str = "guest") -> Dict[str, Any]:
        return json.loads(self._progress_path(speaker_id).read_text(encoding="utf-8"))

    def _save_progress(self, data: Dict[str, Any], speaker_id: str = "guest") -> None:
        self._progress_path(speaker_id).write_text(json.dumps(data, indent=2), encoding="utf-8")

    @ami_tool
    def list_lessons(self) -> str:
        """List available lesson seeds under teacher filespace/lessons."""
        root = self.filespace / "lessons"
        root.mkdir(parents=True, exist_ok=True)
        # seed one default lesson
        seed = root / "welcome.md"
        if not seed.is_file():
            seed.write_text(
                "# Welcome\n\nA short hello lesson. Practice saying your name and today's date.\n",
                encoding="utf-8",
            )
        files = sorted(root.glob("*.md"))
        if not files:
            return "(no lessons)"
        return "\n".join(f"- {f.stem}: {f}" for f in files)

    @ami_tool
    def start_lesson(self, lesson_id: str = "welcome", speaker_id: str = "guest") -> str:
        """Load a lesson markdown by id (filename stem) for this speaker."""
        path = self.filespace / "lessons" / f"{lesson_id}.md"
        if not path.is_file():
            self.list_lessons()
            path = self.filespace / "lessons" / f"{lesson_id}.md"
        if not path.is_file():
            return f"lesson not found: {lesson_id}"
        body = path.read_text(encoding="utf-8")
        return f"lesson={lesson_id} speaker={speaker_id}\n\n{body}"

    @ami_tool
    def mark_lesson_done(self, lesson_id: str, speaker_id: str = "guest") -> str:
        """Record that a lesson was completed for speaker_id (guest if unknown)."""
        data = self._load_progress(speaker_id)
        done = list(data.get("lessons_done") or [])
        if lesson_id not in done:
            done.append(lesson_id)
        data["lessons_done"] = done
        self._save_progress(data, speaker_id)
        return f"recorded {lesson_id} for {speaker_id}"

    @ami_tool
    def progress_for(self, speaker_id: str = "guest") -> str:
        """Show lesson progress for a speaker_id (from Vox claim when available)."""
        data = self._load_progress(speaker_id)
        done = data.get("lessons_done") or []
        return f"speaker={speaker_id} done={done or '[]'}"

    @ami_tool
    def safe_quiz(self, topic: str = "numbers") -> str:
        """Return a short educational quiz prompt (no open-web browse)."""
        topic = (topic or "numbers").strip().lower()
        quizzes = {
            "numbers": "What is 3 + 4? What comes after 9?",
            "reading": "Read aloud: The cat sat on the mat. What sat?",
            "kindness": "Name one kind thing you can do for someone at home today.",
        }
        return quizzes.get(topic, quizzes["numbers"])
