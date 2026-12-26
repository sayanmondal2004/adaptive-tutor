from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from llm_client import generate_question, grade_answer
from memory_client import get_all_memories, get_weaknesses, mark_resolved, save_mistake

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

asked_by_student: dict[str, list[str]] = {}


class QReq(BaseModel):
    student_id: str
    default_topic: str = "python_loops"


class SReq(BaseModel):
    student_id: str
    topic: str
    question: str
    user_answer: str


@app.get("/")
def home():
    return FileResponse(Path(__file__).resolve().parent.parent / "frontend" / "index.html")


@app.post("/question")
def question(req: QReq):
    weak = get_weaknesses(req.student_id)
    topic = weak[-1]["topic"] if weak else req.default_topic
    history = asked_by_student.setdefault(req.student_id, [])
    generated = generate_question(topic, weak, asked=history)
    history.append(generated["question"])
    return {
        "topic": topic,
        "targeted_from_memory": len(weak) > 0,
        "question": generated["question"],
        "reason": generated["reason"],
    }


@app.post("/submit")
def submit(req: SReq):
    result = grade_answer(req.topic, req.question, req.user_answer)
    if result["correct"]:
        mark_resolved(req.student_id, req.topic)
        return {"feedback": f"Correct! {result['feedback']}"}
    save_mistake(req.student_id, req.topic, result["misconception"])
    return {"feedback": f"Wrong — {result['feedback']}"}


@app.get("/memories/{student_id}")
def memories(student_id: str):
    return {"memories": get_all_memories(student_id)}
