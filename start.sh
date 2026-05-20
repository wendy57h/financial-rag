#!/bin/bash
set -e

echo "============================================"
echo "  金融文档智能问答系统 - Financial RAG"
echo "============================================"

# Create data directories
mkdir -p data/uploads data/parsed data/chroma_db

# Check if backend venv exists, create if not
if [ ! -d "backend/.venv" ]; then
    echo "Creating Python virtual environment..."
    cd backend
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cd ..
else
    echo "Using existing virtual environment"
fi

# Start backend in background
echo ""
echo "Starting backend (FastAPI) on http://localhost:8000"
cd backend
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
cd ..

# Wait for backend to be ready
echo "Waiting for backend to start..."
sleep 3

# Install frontend deps and start
echo ""
echo "Starting frontend (React) on http://localhost:5173"
cd frontend
if [ ! -d "node_modules" ]; then
    echo "Installing frontend dependencies..."
    npm install
fi
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "============================================"
echo "  All services started!"
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5173"
echo "  API Docs: http://localhost:8000/docs"
echo "============================================"
echo ""
echo "Press Ctrl+C to stop all services"

# Wait for Ctrl+C
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo 'Stopped.'; exit 0" INT
wait
