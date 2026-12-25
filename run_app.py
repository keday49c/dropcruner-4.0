"""Sobe o DropCruner Comercial (Fase 1). Uso: python run_app.py"""
import os
import uvicorn
from app.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("DROPCRUNER_PORT", "8790")))
