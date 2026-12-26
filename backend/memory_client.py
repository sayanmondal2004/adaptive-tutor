import json
from datetime import datetime, timezone
from pathlib import Path

STORE_PATH = Path(__file__).with_name("memories.json")

def _load():
    return json.loads(STORE_PATH.read_text(encoding="utf-8")) if STORE_PATH.exists() else {}

def _save(data):
    STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

def save_mistake(student_id, topic, misconception):
    data = _load()
    data.setdefault(student_id, []).append({
        "topic": topic,
        "misconception": misconception,
        "status": "weak",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    })
    _save(data)

def get_weaknesses(student_id):
    return [m for m in _load().get(student_id, []) if m.get("status") != "mastered"]

def mark_resolved(student_id, topic):
    data = _load()
    for m in data.get(student_id, []):
        if m.get("topic") == topic:
            m["status"] = "mastered"
    _save(data)

def get_all_memories(student_id):
    return _load().get(student_id, [])
