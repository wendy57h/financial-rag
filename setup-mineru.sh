#!/bin/bash
set -e

MINERU_DIR="mineru"
VENV_DIR="mineru_venv"
MINERU_REPO="https://github.com/opendatalab/MinerU.git"

echo "============================================"
echo "  MinerU 解析服务 - 自动安装脚本"
echo "============================================"

# 1. Check Python 3.12
echo ""
echo "[1/4] 检查 Python 3.12..."
if command -v python3.12 &> /dev/null; then
    PYTHON="python3.12"
elif command -v python3 &> /dev/null && python3 --version 2>&1 | grep -q "3.12"; then
    PYTHON="python3"
else
    echo "错误：未找到 Python 3.12"
    echo ""
    echo "请安装 Python 3.12："
    echo "  macOS:   brew install python@3.12"
    echo "  Ubuntu:  sudo apt install python3.12 python3.12-venv"
    echo "  Windows: 从 https://www.python.org/downloads/ 下载"
    exit 1
fi
echo "  找到: $($PYTHON --version)"

# 2. Clone MinerU repo
echo ""
echo "[2/4] 克隆 MinerU 源码..."
if [ -d "$MINERU_DIR/.git" ]; then
    echo "  mineru/ 已存在，跳过克隆"
elif [ -d "$MINERU_DIR" ]; then
    echo "  mineru/ 目录存在但不是 git 仓库，将重新克隆"
    rm -rf "$MINERU_DIR"
    git clone "$MINERU_REPO" "$MINERU_DIR"
else
    git clone "$MINERU_REPO" "$MINERU_DIR"
fi

# 3. Create venv and install
echo ""
echo "[3/4] 创建虚拟环境并安装依赖..."
if [ ! -d "$VENV_DIR" ]; then
    $PYTHON -m venv "$VENV_DIR"
    echo "  虚拟环境已创建"
else
    echo "  虚拟环境已存在，跳过创建"
fi

source "$VENV_DIR/bin/activate"
pip install -q --upgrade pip

echo "  正在安装 MinerU（可能需要几分钟）..."
cd "$MINERU_DIR"
pip install -q -e .
cd ..

echo "  安装完成"

# 4. Start MinerU service
echo ""
echo "[4/4] 启动 MinerU 服务..."
echo "  服务地址: http://127.0.0.1:55556"
echo ""
echo "============================================"
echo "  MinerU 服务已启动！"
echo "  按 Ctrl+C 停止"
echo "============================================"
echo ""

python -m mineru.cli.fast_api --host 127.0.0.1 --port 55556
