# EasyDataset-py

[English](./README.md) | 简体中文

EasyDataset-py 是一个面向 LLM 微调数据集、测试集生成的轻量化工具。我们受到了 [ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) 的启发，本项目也是模仿该项目的核心工作流开发的 Python/Flask 版本。

## 为什么开发这个项目

[ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) 是一个功能完整、体验现代的数据集合成工具，适合在较新的浏览器和桌面环境中使用。

我们开发 EasyDataset-py 的主要原因是：支持 Chrome 60+ 的电脑浏览器。为此，本项目避免依赖较新的前端框架运行时能力，使用更朴素的服务端渲染、原生 JavaScript 和传统表单/API 交互，方便在内网、旧系统、旧版浏览器环境中部署和使用。

## 当前已完成功能

- 项目管理：创建项目、扫描项目列表、查看项目状态。项目名称限制为最多 10 个字符，仅支持英文、数字和下划线。
- 文件导入：支持 `.txt` 和 `.md` 文件导入，Web 端支持多文件上传。
- 文本分块：支持 `recursive` 和 `text` 两种分块策略，可配置 chunk size 和 overlap。
- LLM 配置：支持一个 OpenAI 兼容接口的默认模型配置，包括 endpoint、api key、model id。
- 问题生成：基于文本分块调用 LLM 生成训练问题，支持中文和英文提示词。
- 答案生成：基于问题和原文分块调用 LLM 生成答案，形成训练集记录。
- 测试集生成：支持判断题、单选题、多选题、简答题、开放题等测试集条目生成。
- 测试集导入：Web 端支持导入 JSON 格式测试题。导入时忽略 `chunk_id` 和 `question_index`，题目编号由数据库自动生成。
- 导入帮助文档：测试集导入窗口内置 Markdown 帮助，包含各题型字段说明和 JSON 示例。
- 模型评测：支持配置评测模型、创建客观题题库、运行模型评测任务、查看逐题结果，并生成/下载 Markdown 评测总结。
- 题库详情：支持按题型分类查看题库中的题目，并分页浏览。
- 数据导出：训练集支持 JSON 和 JSONL 导出；测试集支持 JSON 和 JSONL 导出，并可按题型过滤。
- Web 控制台：提供项目首页、项目控制台、文件、任务、分块、训练集、测试集、模型评测等页面。访问 `/` 会自动跳转到 `/console`。
- Web 访问密码：支持通过 CLI 设置、清除、查看网页控制台密码。
- 后台任务：支持导入、分块、问题生成、答案生成、测试集生成、模型评测、评测总结、导出等任务的状态记录、进度展示和取消标记。
- 日志：支持将应用日志滚动写入 `log/` 目录，包括 LLM 请求重试诊断信息。
- CLI：提供项目初始化、导入、分块、生成问题、生成答案、生成测试集、导出、状态查看、配置管理、密码管理等命令。

## 尚未完成的功能

上游 [ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) 已经包含大量更完整的能力，本项目目前还没有完整实现。未完成能力可以参考上游项目的功能列表，主要包括：

- PDF、DOCX、EPUB、图片、ZIP 等更多格式的智能解析与导入。
- Markdown 结构感知分块、代码感知分块、token 分块、自定义分隔符、可视化分段调参等更完整的分块能力。
- 领域标签树、自动打标、GA Pair、多轮对话数据集、数据蒸馏等高级数据生成能力。
- AI 数据质量评估、模型 Arena 人工盲测等完整评测系统。
- 多 Provider 管理、视觉模型支持、模型测试 Playground、资源监控、Token/API 调用统计。
- Alpaca、ShareGPT、Multilingual-Thinking 等更丰富的导出格式，以及平衡导出、LLaMA Factory 配置生成、Hugging Face 上传。
- 多语言界面、桌面客户端、Dataset Square 等完整产品化体验。

也就是说，EasyDataset-py 当前更偏向“旧浏览器兼容优先的轻量版本”，并不是上游 easy-dataset 的完整替代品。

## 技术栈

- Python 3.12
- Flask 3：Web API 与服务端页面入口。
- Click：命令行工具。
- SQLite：项目数据、分块、问题、答案、测试集、任务等本地持久化。
- 原生 HTML/CSS/JavaScript：Web 控制台，不依赖 React/Vue/Next.js 等现代前端框架。
- OpenAI Compatible Chat Completions API：LLM 调用接口。
- Gunicorn：生产环境 WSGI 服务。
- uv：依赖管理与运行环境。
- Docker：容器化部署。

## 快速开始

安装依赖：

```bash
uv sync
```

创建项目：

```bash
uv run easydataset init demo
```

导入文本或 Markdown 文件：

```bash
uv run easydataset import ./example.md --project-dir ./projects/demo
```

配置 OpenAI 兼容模型：

```bash
uv run easydataset config set endpoint https://example.com/v1 --project-dir ./projects/demo
uv run easydataset config set api_key your-api-key --project-dir ./projects/demo
uv run easydataset config set model_id your-model --project-dir ./projects/demo
```

生成训练集：

```bash
uv run easydataset split --project-dir ./projects/demo
uv run easydataset generate-questions --project-dir ./projects/demo --language zh
uv run easydataset generate-answers --project-dir ./projects/demo --language zh
uv run easydataset export jsonl --project-dir ./projects/demo
```

启动 Web 服务：

```bash
uv run flask --app src.app run --host 127.0.0.1 --port 5000
```

然后访问：

```text
http://127.0.0.1:5000/
```

根路径会自动重定向到 `/console`。

## 测试集与模型评测

测试集既可以从分块生成，也可以在 Web 控制台导入 JSON 文件。导入格式支持以下 `question_type`：

- `true_false`
- `single_choice`
- `multiple_choice`
- `short_answer`
- `open_ended`

导入题目时，`tags` 为可选字段，`chunk_id` 会被忽略，`question_index` 由 SQLite 入库后自动生成。导入窗口的问号按钮可以打开 Markdown 帮助文档，查看所有题型的字段说明和示例。

模型评测页面目前支持由单选题、多选题、判断题组成的客观题题库。配置 OpenAI 兼容的评测模型后，可以创建题库、运行评测任务、查看逐题答案和正确情况，并生成 Markdown 格式的评测总结。

## Docker 部署

构建镜像：

```bash
docker build -t easydataset-py:latest .
```

启动或重启容器：

```bash
chmod +x ./docker-deploy.sh
./docker-deploy.sh
```

部署脚本会启动名为 `easydataset` 的容器，将本地 `src/`、`projects/` 和 `log/` 挂载到容器中，并在宿主机暴露 Web 控制台：

```text
http://127.0.0.1:5000/
```

如果是从旧容器升级，并且旧容器创建时还没有 `log/` 挂载，不能只执行 restart，建议删除旧容器后重建：

```bash
docker rm -f easydataset
./docker-deploy.sh
```

已有项目数据库会在打开项目时自动迁移。生产环境升级前请先备份 `projects/` 目录。

## 致谢

感谢 [ConardLi/easy-dataset](https://github.com/ConardLi/easy-dataset) 提供的产品思路、功能设计和参考实现。EasyDataset-py 的目标是在旧版电脑浏览器环境中复刻其核心数据集制作流程。
