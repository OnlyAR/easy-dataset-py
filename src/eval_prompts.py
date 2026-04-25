"""Prompt templates for evaluation dataset generation."""

from __future__ import annotations

from .prompts import normalize_generation_language


EVAL_SYSTEM_PROMPTS = {
    "en": (
        "You are an expert in designing evaluation questions from source text. "
        "Generate only high-quality questions grounded strictly in the provided text. "
        "Return only valid JSON with no markdown fences, no commentary, and no extra text."
    ),
    "zh": (
        "你是一名测试集题目设计专家。"
        "你只能依据给定原文生成高质量测试题。"
        "只返回合法 JSON，不要 markdown 代码块，不要解释，不要额外文本。"
    ),
}


def get_eval_system_prompt(language: str) -> str:
    return EVAL_SYSTEM_PROMPTS[normalize_generation_language(language)]


def build_eval_user_prompt(chunk_content: str, question_type: str, count: int, language: str) -> str:
    normalized_language = normalize_generation_language(language)
    if normalized_language == "zh":
        return _build_eval_user_prompt_zh(chunk_content, question_type, count)
    return _build_eval_user_prompt_en(chunk_content, question_type, count)


def _build_eval_user_prompt_zh(chunk_content: str, question_type: str, count: int) -> str:
    templates = {
        "true_false": (
            "请基于原文生成 {count} 道判断题。\n"
            "要求：题目表述清晰，不得含糊；答案必须明确是 ✅ 或 ❌；允许适度设计错误陈述作为干扰项，但必须仍可由原文判定。\n"
            "输出格式：只返回 JSON 数组，数组元素结构为 "
            '[{{"question":"题目内容","correctAnswer":"✅"}}]。'
        ),
        "single_choice": (
            "请基于原文生成 {count} 道单选题。\n"
            "要求：每题 4 个选项，且只有 1 个正确答案；干扰项要有迷惑性但不能与原文冲突过度；正确答案字段使用 A/B/C/D。\n"
            "输出格式：只返回 JSON 数组，数组元素结构为 "
            '[{{"question":"题目内容","options":["选项A","选项B","选项C","选项D"],"correctAnswer":"B"}}]。'
        ),
        "multiple_choice": (
            "请基于原文生成 {count} 道多选题。\n"
            "要求：每题 4 个选项，至少 2 个正确答案；正确答案字段使用由字母组成的数组，如 [\"A\", \"C\"]。\n"
            "输出格式：只返回 JSON 数组，数组元素结构为 "
            '[{{"question":"题目内容","options":["选项A","选项B","选项C","选项D"],"correctAnswer":["A","C"]}}]。'
        ),
        "short_answer": (
            "请基于原文生成 {count} 道简答题。\n"
            "要求：问题必须可以由原文直接作答；答案简洁准确。\n"
            "输出格式：只返回 JSON 数组，数组元素结构为 "
            '[{{"question":"题目内容","correctAnswer":"标准答案"}}]。'
        ),
        "open_ended": (
            "请基于原文生成 {count} 道开放题。\n"
            "要求：问题应鼓励综合概括，但标准答案仍必须严格基于原文；答案可以较完整。\n"
            "输出格式：只返回 JSON 数组，数组元素结构为 "
            '[{{"question":"题目内容","correctAnswer":"参考答案"}}]。'
        ),
    }
    template = templates.get(question_type)
    if template is None:
        raise ValueError(f"Unsupported eval question type: {question_type}")
    return (
        "# 任务\n"
        + template.format(count=count)
        + "\n\n# 通用约束\n"
        "1. 所有题目和答案都必须严格基于原文，不得引入外部知识。\n"
        "2. 题目之间尽量覆盖不同信息点，避免重复。\n"
        "3. 不要提问作者、章节、目录等元信息。\n\n"
        "# 原文\n"
        f"{chunk_content}"
    )


def _build_eval_user_prompt_en(chunk_content: str, question_type: str, count: int) -> str:
    templates = {
        "true_false": (
            "Generate {count} true/false questions from the source text.\n"
            "Requirements: each question must be unambiguous; correctAnswer must be ✅ or ❌.\n"
            'Output only a JSON array like [{{"question":"...","correctAnswer":"✅"}}].'
        ),
        "single_choice": (
            "Generate {count} single-choice questions from the source text.\n"
            "Requirements: 4 options per question, exactly one correct answer; correctAnswer must be A/B/C/D.\n"
            'Output only a JSON array like [{{"question":"...","options":["A","B","C","D"],"correctAnswer":"B"}}].'
        ),
        "multiple_choice": (
            "Generate {count} multiple-choice questions from the source text.\n"
            "Requirements: 4 options per question, at least two correct answers; correctAnswer must be an array like [\"A\", \"C\"].\n"
            'Output only a JSON array like [{{"question":"...","options":["A","B","C","D"],"correctAnswer":["A","C"]}}].'
        ),
        "short_answer": (
            "Generate {count} short-answer questions from the source text.\n"
            "Requirements: each question must be directly answerable from the text; answers should be concise and accurate.\n"
            'Output only a JSON array like [{{"question":"...","correctAnswer":"Standard answer"}}].'
        ),
        "open_ended": (
            "Generate {count} open-ended questions from the source text.\n"
            "Requirements: questions may ask for synthesis, but answers must still be grounded strictly in the source.\n"
            'Output only a JSON array like [{{"question":"...","correctAnswer":"Reference answer"}}].'
        ),
    }
    template = templates.get(question_type)
    if template is None:
        raise ValueError(f"Unsupported eval question type: {question_type}")
    return (
        "# Task\n"
        + template.format(count=count)
        + "\n\n# General Constraints\n"
        "1. Every question and answer must be grounded strictly in the source text.\n"
        "2. Cover different information points when possible.\n"
        "3. Do not ask about author, chapters, or other meta information.\n\n"
        "# Source Text\n"
        f"{chunk_content}"
    )
