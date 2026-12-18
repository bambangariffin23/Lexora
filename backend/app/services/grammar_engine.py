from dataclasses import dataclass
import re
from typing import Literal

QuestionType = Literal["cloze", "slot_fill", "word_form", "self_assess"]

VALID_QUESTION_TYPES: set[str] = {"cloze", "slot_fill", "word_form", "self_assess"}


@dataclass(frozen=True)
class GrammarEvaluationResult:
    normalized_submission: str
    is_correct: bool | None
    feedback: str


def normalize_grammar_answer(text: str) -> str:
    """Normalize whitespace and capitalization without altering meaning."""
    collapsed = " ".join(text.strip().split())
    collapsed = re.sub(r"\s+([.,!?;:])", r"\1", collapsed)
    return collapsed.casefold()


def evaluate_drill_answer(
    *,
    question_type: str,
    submitted_answer: str,
    accepted_answers: list[str],
    explanation: str | None = None,
    ambiguity_flag: bool = False,
    self_grade: bool | None = None,
) -> GrammarEvaluationResult:
    """Evaluate a user's grammar drill answer independently of SRS."""
    norm_sub = normalize_grammar_answer(submitted_answer)

    if not norm_sub:
        raise ValueError("Submitted answer cannot be empty")

    ambiguity_notice = (
        "Catatan: Soal ini ditandai memiliki lebih dari satu interpretasi yang dapat diterima."
        if ambiguity_flag
        else ""
    )

    if question_type == "self_assess":
        parts = []
        if self_grade is True:
            parts.append("Penilaian mandiri: Benar.")
        elif self_grade is False:
            parts.append("Penilaian mandiri: Perlu diperbaiki.")
        else:
            parts.append("Jawaban tersimpan. Bandingkan dengan referensi jawaban di bawah lalu tentukan penilaian mandiri.")
        if accepted_answers:
            parts.append(f"Referensi jawaban: {', '.join(accepted_answers)}.")
        if explanation:
            parts.append(f"Penjelasan: {explanation}")
        if ambiguity_notice:
            parts.append(ambiguity_notice)
        return GrammarEvaluationResult(
            normalized_submission=norm_sub,
            is_correct=self_grade,
            feedback=" ".join(parts),
        )

    normalized_accepted = {normalize_grammar_answer(ans) for ans in accepted_answers if ans.strip()}
    is_correct = norm_sub in normalized_accepted

    parts = []
    if is_correct:
        parts.append("Jawaban benar.")
    else:
        parts.append(f"Jawaban belum tepat. Jawaban yang diterima: {', '.join(accepted_answers)}.")

    if explanation:
        parts.append(f"Penjelasan: {explanation}")
    if ambiguity_notice:
        parts.append(ambiguity_notice)

    return GrammarEvaluationResult(
        normalized_submission=norm_sub,
        is_correct=is_correct,
        feedback=" ".join(parts),
    )
