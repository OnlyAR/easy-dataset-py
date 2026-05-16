#!/bin/bash
set -e

CONTAINER_NAME="easydataset"
IMAGE="easydataset-py:latest"
HOST_PORT=5000
CONTAINER_PORT=5000

# 获取脚本所在目录
PROJECT_ROOT="$(pwd)"
SRC_DIR="${PROJECT_ROOT}/src"
PROJECTS_DIR="${PROJECT_ROOT}/projects"
LOG_DIR="${PROJECT_ROOT}/log"

# 如果没有 projects/log 目录，就创建
if [ ! -d "$PROJECTS_DIR" ]; then
    echo "创建 projects 目录..."
    mkdir -p "$PROJECTS_DIR"
fi

if [ ! -d "$LOG_DIR" ]; then
    echo "创建 log 目录..."
    mkdir -p "$LOG_DIR"
fi

# 检查容器是否存在
if docker ps -a --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
    echo "容器 '$CONTAINER_NAME' 已存在，正在重启..."
    docker restart "$CONTAINER_NAME"
else
    echo "容器 '$CONTAINER_NAME' 不存在，正在创建新容器..."

    # 确保 projects 目录存在
    mkdir -p "$PROJECTS_DIR"
    mkdir -p "$LOG_DIR"

    docker run -d \
        --name "$CONTAINER_NAME" \
        -p "${HOST_PORT}:${CONTAINER_PORT}" \
        -v "${SRC_DIR}:/app/src" \
        -v "${PROJECTS_DIR}:/app/projects" \
        -v "${LOG_DIR}:/app/log" \
        -e FLASK_ENV=production \
        "$IMAGE"
    echo "容器 '$CONTAINER_NAME' 已启动。"
fi

echo "完成。"
