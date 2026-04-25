# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

EasyDataset-CLI 是一个使用 Python + Flask 重写的 LLM 微调数据集创建工具。从 `easy-dataset-gui/` (Next.js) 参考实现中移植核心功能，开发目标是兼容较旧的系统和浏览器。

## 项目结构

```
easy-dataset-gui/   # 参考 GUI 实现（Next.js 14）
src/                # 新 Python/Flask CLI 实现
pyproject.toml      # Python 项目配置
```

## 核心功能

### 1. 文件处理
- **支持格式**: PDF, Markdown, DOCX, TXT
- **流程**: 上传 → 转为 Markdown → 存入项目 files/ 目录

### 2. 文本分块 (`lib/file/text-splitter.js`)
| 分块策略 | 说明 |
|---------|------|
| `markdown` | 智能 Markdown 感知分块，提取 TOC（默认）|
| `recursive` | LangChain RecursiveCharacterTextSplitter |
| `character` | 固定分隔符分块 |
| `token` | 基于 Token 分块 |
| `code` | 语言感知代码分块 |
| `custom` | 用户自定义分隔符 |

任务配置 (`project/task-config.json`):
```json
{
  "textSplitMinLength": 1500,
  "textSplitMaxLength": 2000,
  "chunkSize": 1500,
  "chunkOverlap": 200,
  "separator": "\n\n",
  "splitType": "markdown"
}
```

### 3. 问题生成
- 基于 LLM 从文本块生成问题
- 支持中文/英文提示词（内置），其他语种提示词可扩展
- **GA（体裁/受众）扩展**: 从不同 GA 对角度生成问题
- 提示词模板见 `easy-dataset-gui/lib/llm/prompts/question.js`

### 4. 答案生成
- 标准提示词和 MGA 增强提示词（`answer.js`, `enhancedAnswer.js`）
- 支持思维链（CoT）并可优化
- 答案类型: `text`, `label`, `custom_format`

### 5. 评估数据集
- 支持生成多种题型：判断题、单选题、多选题、简答题、开放题
- 使用 Judge Model 自动评估模型回答质量
- 支持人工盲测（Arena）对比两个模型

### 6. 用户认证
- **CLI**: 拥有所有权限，可创建用户、列出用户（用户名和密码）
- **Web**: 需要登录验证，支持 Session/Cookie 认证
- 内置用户表，简单密码存储（内网使用）

### 7. 数据库模型

从 Prisma Schema (`easy-dataset-gui/prisma/schema.prisma`) 转换为 Python 模型:

| 模型 | 说明 |
|-----|------|
| `User` | 用户账户（CLI 全权管理）|
| `Projects` | 项目元数据、自定义提示词 |
| `Chunks` | 分块后的文本片段 |
| `Questions` | 生成的问题 |
| `Datasets` | Q&A 对（用于导出） |
| `DatasetConversations` | 多轮对话数据集 |
| `Tags` | 层级标签树 |
| `ModelConfig` | LLM Provider 配置 |
| `Task` | 后台任务跟踪 |
| `GaPairs` | 体裁/受众对（用于问题扩展）|
| `UploadFiles` | 原始上传文件 |
| `CustomPrompts` | 自定义提示词模板 |
| `EvalDatasets` | 评估数据集 |
| `EvalResults` | 评估结果 |
| `LlmUsageLogs` | API 使用统计 |

关键 Task 类型:
- `file-processing` - 转换和分块
- `question-generation` - 生成问题
- `answer-generation` - 生成答案
- `data-distillation` - 数据蒸馏
- `dataset-evaluation` - 评估数据集
- `multi-turn-generation` - 多轮对话
- `eval-generation` - 生成评估集

Task 状态: `0=处理中`, `1=已完成`, `2=失败`, `3=已中断`

## 架构设计

### Flask API 结构

```
src/
├── app.py                    # Flask 应用入口
├── config.py                 # 配置管理
├── models/                   # SQLAlchemy 模型
│   ├── __init__.py
│   ├── user.py               # 用户模型
│   ├── project.py
│   ├── chunk.py
│   ├── question.py
│   ├── dataset.py
│   ├── dataset_conversation.py  # 多轮对话
│   ├── tag.py
│   ├── model_config.py       # LLM 配置
│   ├── task.py
│   ├── ga_pair.py            # GA 对
│   ├── upload_file.py
│   ├── custom_prompt.py
│   ├── eval_dataset.py       # 评估数据集
│   ├── eval_result.py
│   └── llm_usage_log.py
├── schemas/                  # Pydantic 请求/响应模型
│   ├── __init__.py
│   ├── auth.py               # 登录/注册 schema
│   ├── project.py
│   ├── chunk.py
│   ├── question.py
│   └── dataset.py
├── api/                      # API 蓝图
│   ├── __init__.py
│   ├── auth.py               # 登录/登出 API
│   ├── projects.py
│   ├── files.py
│   ├── chunks.py
│   ├── questions.py
│   ├── datasets.py
│   ├── tasks.py
│   └── config.py
├── services/                 # 业务逻辑
│   ├── __init__.py
│   ├── text_splitter.py      # 文本分块实现
│   ├── question_generator.py
│   ├── answer_generator.py
│   ├── llm_client.py         # LLM 调用封装
│   └── task_runner.py       # 后台任务
├── prompts/                  # 提示词模板
│   ├── __init__.py
│   ├── question.py
│   ├── answer.py
│   └── ...
├── utils/                    # 工具函数
│   ├── __init__.py
│   ├── file_processor.py
│   └── ...
└── migrations/              # 数据库迁移
```

### LLM Provider 支持

仅支持一个自定义 Provider（兼容 OpenAI 格式），方便内网部署。

Provider 配置字段: `providerId`, `endpoint`, `apiKey`, `modelId`

## CLI 设计

```bash
# 用户管理（CLI 全权）
easydataset user create <username> <password>  # 创建用户
easydataset user list                          # 列出所有用户

# 项目管理
easydataset init <project_name>        # 创建新项目
easydataset import <file>              # 导入文档
easydataset split [--strategy=markdown] # 分块文档
easydataset generate-questions        # 从文本块生成问题
easydataset generate-answers           # 为问题生成答案
easydataset export [format]            # 导出数据集
easydataset config set <key> <value>    # 设置 LLM 配置
easydataset status                     # 显示项目状态
```

## 数据库

使用 **SQLite** 数据库（通过 `aiosqlite` 支持异步操作）。参考 `easy-dataset-gui/prisma/schema.prisma` 的完整数据模型。

## 关键参考文件

| GUI 文件 | Python 对应 |
|---------|------------|
| `lib/llm/core/index.js` | `services/llm_client.py` |
| `lib/llm/core/providers/*.js` | `services/providers/` |
| `lib/file/text-splitter.js` | `services/text_splitter.py` |
| `lib/services/tasks/*.js` | `services/task_runner.py` |
| `lib/services/questions/index.js` | `services/question_generator.py` |
| `lib/services/datasets/index.js` | `services/answer_generator.py` |
| `lib/llm/prompts/*.js` | `prompts/` |

## 开发命令

本项目使用 **uv** 管理依赖和运行。

```bash
# 安装依赖
uv sync

# 安装额外依赖
uv add <package>

# 运行开发服务器
uv run flask --app src.app run --debug

# 运行 CLI
uv run easydataset <command>

# 数据库初始化
uv run flask db init
uv run flask db migrate
uv run flask db upgrade

# 运行测试
uv run pytest

# 单个测试
uv run pytest tests/test_text_splitter.py -v
```

## 导出格式

支持 Alpaca、ShareGPT、Multilingual-Thinking 等格式，输出 JSON/JSONL 文件。