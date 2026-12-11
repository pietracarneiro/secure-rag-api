from fastapi import FastAPI

from app.modules.auth.router import router as auth_router # Importando as rotas de autenticação
from app.modules.documents.router import router as documents_router
from app.modules.search.router import router as search_router
from app.modules.ask.router import router as ask_router

app = FastAPI(title="Secure RAG API")

# Acoplamos as rotas de auth na nossa API principal
app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(ask_router)

@app.get("/")
def read_root():
    return {"message": "Welcome to the Secure RAG API! The project has started."}

@app.get("/health")
def health_check():
    return {"status": "ok"}
