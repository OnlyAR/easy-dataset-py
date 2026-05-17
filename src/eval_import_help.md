# 测试集 JSON 导入说明

导入文件必须是 UTF-8 编码的 `.json` 文件。内容可以直接是数组，也可以是包含 `data`、`items` 或 `questions` 数组的对象。

导入时会忽略文件中的 `chunk_id` 和 `question_index`。导入题不会关联分块，题号由数据库自增 ID 自动生成。

## 通用字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `question` | 是 | 题目文本。 |
| `question_type` / `questionType` | 视情况 | 题型。可在文件中提供，也可在导入窗口选择默认题型。 |
| `options` | 选择题必填 | 选项数组。单选题和多选题至少 2 个选项。 |
| `correct_answer` / `correctAnswer` | 是 | 标准答案。多选题使用数组。 |
| `tags` | 否 | 标签字符串，多个标签建议用逗号分隔；也支持字符串数组。 |
| `note` | 否 | 备注。 |

支持的题型值：

- `single_choice`：单选题
- `multiple_choice`：多选题
- `true_false`：判断题
- `short_answer`：简答题
- `open_ended`：开放题

## 单选题

`options` 是选项数组，`correct_answer` 是正确选项字母。

```json
[
  {
    "question_type": "single_choice",
    "question": "Python 中用于定义函数的关键字是什么？",
    "options": ["func", "def", "function", "lambda"],
    "correct_answer": "B",
    "tags": "python,基础",
    "note": "考察函数定义语法"
  }
]
```

## 多选题

`options` 是选项数组，`correct_answer` 是正确选项字母数组。

```json
[
  {
    "question_type": "multiple_choice",
    "question": "下面哪些是 Python 的内置数据类型？",
    "options": ["list", "dict", "table", "tuple"],
    "correct_answer": ["A", "B", "D"],
    "tags": ["python", "数据类型"]
  }
]
```

## 判断题

`correct_answer` 建议使用 `✅` 或 `❌`。

```json
[
  {
    "question_type": "true_false",
    "question": "SQLite 是一个嵌入式关系型数据库。",
    "correct_answer": "✅",
    "tags": "database"
  }
]
```

## 简答题

`correct_answer` 是简短标准答案。

```json
[
  {
    "question_type": "short_answer",
    "question": "HTTP 404 状态码通常表示什么？",
    "correct_answer": "请求的资源不存在或未找到。"
  }
]
```

## 开放题

`correct_answer` 是参考答案，可以较长。

```json
[
  {
    "question_type": "open_ended",
    "question": "说明在数据集构建中进行人工审核的价值。",
    "correct_answer": "人工审核可以发现自动生成过程中遗漏的事实错误、歧义表达和格式问题，并帮助统一题目难度与答案标准，从而提升评测结果的可信度。",
    "note": "答案可允许等价表述"
  }
]
```

## 使用默认题型

如果 JSON 中每一项都不写题型，可以在导入窗口选择默认题型。

```json
[
  {
    "question": "Flask 默认使用哪种模板引擎？",
    "options": ["Jinja2", "Mako", "Django Template", "Mustache"],
    "correctAnswer": "A"
  }
]
```

## 包裹对象格式

也支持把数组放在 `data`、`items` 或 `questions` 字段中。

```json
{
  "data": [
    {
      "questionType": "short_answer",
      "question": "JSON 的全称是什么？",
      "correctAnswer": "JavaScript Object Notation"
    }
  ]
}
```
