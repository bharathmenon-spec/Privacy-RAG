#!/bin/bash
# Comprehensive project setup and run script for Privacy-RAG

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"
echo "🔐 Privacy-First Secure RAG Gateway"
echo "Project Root: $PROJECT_ROOT"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Check Python environment
echo -e "${BLUE}Checking Python environment...${NC}"
if [ -d "$PROJECT_ROOT/venv" ]; then
    source "$PROJECT_ROOT/venv/bin/activate"
    echo -e "${GREEN}✓ Virtual environment activated${NC}"
else
    echo -e "${RED}✗ venv not found. Creating...${NC}"
    python3 -m venv venv
    source "$PROJECT_ROOT/venv/bin/activate"
    pip install -r requirements.txt
    python -m spacy download en_core_web_sm
    echo -e "${GREEN}✓ Virtual environment created and dependencies installed${NC}"
fi

# Check if dependencies are installed
python -c "import fastapi" 2>/dev/null || {
    echo -e "${YELLOW}Installing Python dependencies...${NC}"
    pip install -r requirements.txt
    python -m spacy download en_core_web_sm
}

echo ""
echo -e "${BLUE}Checking Node.js environment...${NC}"
if ! command -v node &> /dev/null; then
    echo -e "${RED}✗ Node.js not installed. Please install Node.js 16+${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Node.js $(node -v) installed${NC}"

echo ""
echo -e "${BLUE}Checking frontend dependencies...${NC}"
if [ ! -d "$PROJECT_ROOT/frontend/node_modules" ]; then
    echo -e "${YELLOW}Installing frontend dependencies...${NC}"
    cd "$PROJECT_ROOT/frontend"
    npm install
fi
echo -e "${GREEN}✓ Frontend dependencies ready${NC}"

echo ""
echo -e "${GREEN}════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}✓ All checks passed! Ready to run.${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════${NC}"
echo ""
echo -e "${YELLOW}Starting services...${NC}"
echo ""

# Function to clean up on exit
cleanup() {
    echo ""
    echo -e "${YELLOW}Shutting down services...${NC}"
    jobs -p | xargs kill 2>/dev/null || true
    echo -e "${GREEN}Services stopped${NC}"
}
trap cleanup EXIT

# Start backend
echo -e "${BLUE}[Backend]${NC} Starting FastAPI on http://localhost:8000..."
cd "$PROJECT_ROOT"
source venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
sleep 3

# Start frontend
echo -e "${BLUE}[Frontend]${NC} Starting React on http://localhost:3000..."
cd "$PROJECT_ROOT/frontend"
npm run dev &
FRONTEND_PID=$!
sleep 3

echo ""
echo -e "${GREEN}════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}✓ All services running!${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════${NC}"
echo ""
echo -e "${BLUE}Services:${NC}"
echo "  • Backend API:   ${GREEN}http://localhost:8000${NC}"
echo "  • API Docs:      ${GREEN}http://localhost:8000/docs${NC}"
echo "  • Frontend UI:   ${GREEN}http://localhost:3000${NC}"
echo ""
echo -e "${BLUE}Demo Accounts:${NC}"
echo "  • admin / admin123 (Super Admin - L3)"
echo "  • shreshth / eng123 (Employee - L1)"
echo "  • priya / mgr123 (Manager - L2)"
echo ""
echo -e "${YELLOW}Press Ctrl+C to stop all services${NC}"
echo ""

# Wait for both processes
wait
