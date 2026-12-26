import json
import os
import re
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

FALLBACK_BANK = {
    "python_loops": [
        (
            "Last value of i in: for i in range(3): pass",
            "Confused range(n) stop value with last index",
            "range(3) yields 0, 1, 2 (last value is 2).",
        ),
        (
            "How many times does 'hi' print in: for i in range(1, 4): print('hi')",
            "Off-by-one error on range(start, stop)",
            "range(1, 4) has 3 values: 1, 2, 3.",
        ),
        (
            "What is sum after: s = 0\\nfor x in [2, 4, 6]: s += x",
            "Misread accumulator update",
            "s accumulates 2 + 4 + 6 = 12.",
        ),
    ],
}


def _extract_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
    return json.loads(cleaned)


def _call_gemini(prompt: str) -> str | None:
    if not API_KEY:
        return None
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            res = client.post(ENDPOINT, params={"key": API_KEY}, json=payload)
            res.raise_for_status()
            data = res.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as exc:
        print(f"[llm_client] Gemini error: {exc}")
        return None


def generate_question(topic: str, weaknesses: list[dict], asked: list[str] | None = None) -> dict:
    asked = asked or []
    past_notes = [w.get("misconception", "") for w in weaknesses if w.get("misconception")]
    prompt = f"""
You are a programming tutor for a beginner student.
Topic: {topic}
Past unresolved misconceptions: {json.dumps(past_notes)}
Questions already asked (DO NOT repeat or paraphrase these): {json.dumps(asked[-8:])}

Return ONLY valid JSON with these exact keys:
{{
  "question": "one concise coding/output question",
  "reason": "one short sentence explaining why this question was chosen"
}}
""".strip()

    raw = _call_gemini(prompt)
    if raw:
        try:
            parsed = _extract_json(raw)
            q = str(parsed.get("question", "")).strip()
            formatted = f"[{topic}] {q}"
            if q and formatted not in asked:
                return {
                    "question": formatted,
                    "reason": str(parsed.get("reason", "Adaptive LLM question")).strip(),
                }
        except Exception:
            pass

    bank = FALLBACK_BANK.get(topic, FALLBACK_BANK["python_loops"])
    for q, _, _ in bank:
        formatted = f"[{topic}] {q}"
        if formatted not in asked:
            return {
                "question": formatted,
                "reason": "Reinforcing past mistake (fallback)" if past_notes else "Baseline check (fallback)",
            }
    q, _, _ = bank[len(asked) % len(bank)]
    return {"question": f"[{topic}] {q}", "reason": "Rotating fallback question"}


def grade_answer(topic: str, question: str, user_answer: str) -> dict:
    prompt = f"""
Grade this beginner student's programming answer.
Topic: {topic}
Question: {question}
Student answer: {user_answer}

Return ONLY valid JSON with these exact keys:
{{
  "correct": true or false,
  "misconception": "short root cause if wrong, or empty string if right",
  "feedback": "brief, encouraging explanation"
}}
""".strip()

    raw = _call_gemini(prompt)
    if raw:
        try:
            parsed = _extract_json(raw)
            return {
                "correct": bool(parsed.get("correct", False)),
                "misconception": str(parsed.get("misconception", "")).strip(),
                "feedback": str(parsed.get("feedback", "")).strip() or "Answer reviewed.",
            }
        except Exception:
            pass

    ans = user_answer.strip()
    if "range(3)" in question:
        ok = ans == "2"
        return {
            "correct": ok,
            "misconception": "" if ok else "Confused range(n) stop value with last index",
            "feedback": "Correct! (fallback)" if ok else "Wrong — range(3) gives 0, 1, 2 (last value is 2).",
        }
    if "range(1, 4)" in question:
        ok = ans == "3"
        return {
            "correct": ok,
            "misconception": "" if ok else "Off-by-one error on range(start, stop)",
            "feedback": "Correct! (fallback)" if ok else "Wrong — range(1, 4) runs 3 times.",
        }
    ok = ans == "12"
    return {
        "correct": ok,
        "misconception": "" if ok else "Misread accumulator update",
        "feedback": "Correct! (fallback)" if ok else "Wrong — 2 + 4 + 6 = 12.",
    }
