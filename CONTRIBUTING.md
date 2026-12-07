# Contributing to Campus404

1. Copy `.env.example` to `.env` if running with Docker Compose.
2. Never commit `__pycache__/`, `.venv/`, `.env`, `*.db`, or `node_modules/`.
3. Run both backend tests and frontend lint/build checks before opening a pull request:

```bash
cd server && pip install -r requirements.txt && python -m unittest discover -s tests
cd ../client && npm ci && npm run lint && npm run build
```
