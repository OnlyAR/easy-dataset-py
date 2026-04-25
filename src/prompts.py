"""Prompt templates for LLM-backed generation."""

from __future__ import annotations

SUPPORTED_GENERATION_LANGUAGES = {"en", "zh"}

QUESTION_SYSTEM_PROMPTS = {
    "en": (
        "You are a training-data question generation expert. "
        "Read the source carefully, identify core facts, concepts, relations, and conclusions, "
        "then produce high-quality, answerable questions for supervised fine-tuning. "
        "Every question must be grounded strictly in the source text. "
        "Return only valid JSON with no markdown fences, no commentary, and no extra text."
    ),
    "zh": (
        "你是一名训练数据问题生成专家。"
        "你需要认真阅读原文，识别其中的核心事实、概念、关系和结论，"
        "并据此生成适合监督微调的数据集问题。"
        "所有问题都必须严格依据原文内容。"
        "只返回合法 JSON，不要 markdown 代码块，不要解释，不要额外文本。"
    ),
}

ANSWER_SYSTEM_PROMPTS = {
    "en": (
        "You are a fine-tuning dataset answer generation expert. "
        "Answer each question using only the provided source text. "
        "Your answer must be accurate, relevant, logically consistent, and fully grounded in the source. "
        "Do not fabricate details. Do not mention references such as 'the text says' or 'according to the source'. "
        "Return only valid JSON with no markdown fences, no commentary, and no extra text."
    ),
    "zh": (
        "你是一名微调数据集答案生成专家。"
        "你只能依据提供的原文回答问题。"
        "答案必须准确、相关、逻辑一致，并严格以原文内容为依据。"
        "不得编造信息，不得出现“原文提到”“根据材料”“参考内容显示”等引用性表达。"
        "只返回合法 JSON，不要 markdown 代码块，不要解释，不要额外文本。"
    ),
}


def normalize_generation_language(language: str | None) -> str:
    normalized = (language or "en").strip().lower()
    if normalized not in SUPPORTED_GENERATION_LANGUAGES:
        raise ValueError(f"Unsupported generation language: {language}")
    return normalized


def get_question_system_prompt(language: str) -> str:
    return QUESTION_SYSTEM_PROMPTS[normalize_generation_language(language)]


def get_answer_system_prompt(language: str) -> str:
    return ANSWER_SYSTEM_PROMPTS[normalize_generation_language(language)]


def build_question_user_prompt(chunk_content: str, question_count: int, language: str) -> str:
    normalized_language = normalize_generation_language(language)
    if normalized_language == "zh":
        return (
            "# 任务\n"
            f"请阅读下面的原文，生成 {question_count} 个高质量且互不重复的问题。\n\n"
            "# 要求\n"
            "1. 每个问题都必须能直接从原文中找到答案依据。\n"
            "2. 问题应覆盖原文中不同的主题、层次或角度，避免重复。\n"
            "3. 问题表述要自然、清晰、无歧义，不要写成提示语或命令句。\n"
            "4. 不要提问作者、章节、目录、文档结构等元信息。\n"
            "5. 不要使用“原文中提到”“文档里说”等生硬表述。\n"
            "6. 输出问题时请使用中文。\n\n"
            "# 输出格式\n"
            "请只返回合法 JSON 数组，数组元素必须全部是字符串。\n"
            "不要输出 markdown 代码块，不要输出数组外的任何解释。\n"
            "严格使用以下结构：\n"
            "[\"问题1\", \"问题2\"]\n\n"
            "# 原文\n"
            f"原文：\n{chunk_content}"
        )
    return (
        "# Task\n"
        f"Read the source text below and generate {question_count} high-quality, non-duplicative questions.\n\n"
        "# Requirements\n"
        "1. Every question must be answerable directly from the source text.\n"
        "2. Cover different themes, levels, or perspectives from the passage.\n"
        "3. Wording must be natural, clear, and unambiguous.\n"
        "4. Do not ask about author, chapters, table of contents, or other meta information.\n"
        "5. Avoid unnatural phrases like 'according to the article' or 'in the text'.\n"
        "6. Output the questions in English.\n\n"
        "# Output Format\n"
        "Return only a valid JSON array containing strings.\n"
        "Do not output markdown fences or any explanation outside the array.\n"
        "Follow this exact structure:\n"
        "[\"Question 1\", \"Question 2\"]\n\n"
        "# Source Text\n"
        f"Source text:\n{chunk_content}"
    )


def build_answer_user_prompt(chunk_content: str, question: str, language: str) -> str:
    normalized_language = normalize_generation_language(language)
    if normalized_language == "zh":
        return (
            "# 任务\n"
            "请仅根据下面提供的原文回答问题，并使用中文作答。\n\n"
            "# 要求\n"
            "1. 答案必须严格基于原文内容，不得补充外部知识。\n"
            "2. 答案必须准确、完整、与问题直接相关。\n"
            "3. 如果原文能支持详细回答，就不要过度简写。\n"
            "4. 不要出现“根据原文”“参考材料”“文中提到”等引用性表达。\n"
            "5. 只返回 JSON，不要附加解释或分析过程。\n\n"
            "# 输出格式\n"
            "请只返回合法 JSON 对象，并严格使用以下结构：\n"
            "{\"answer\": \"最终答案\"}\n\n"
            "# 问题\n"
            f"问题：\n{question}\n\n"
            "# 原文\n"
            f"原文：\n{chunk_content}"
        )
    return (
        "# Task\n"
        "Answer the question using only the source text below.\n\n"
        "# Requirements\n"
        "1. The answer must be strictly grounded in the source text.\n"
        "2. The answer must be accurate, complete, and directly relevant to the question.\n"
        "3. If the source supports a detailed answer, do not oversimplify it.\n"
        "4. Do not use reference-style phrases such as 'according to the source' or 'the text mentions'.\n"
        "5. Return only JSON, with no extra analysis.\n\n"
        "# Output Format\n"
        "Return only a valid JSON object and follow this exact structure:\n"
        "{\"answer\": \"Final answer\"}\n\n"
        "# Question\n"
        f"Question:\n{question}\n\n"
        "# Source Text\n"
        f"Source text:\n{chunk_content}"
    )
