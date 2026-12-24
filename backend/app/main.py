from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import close_db_pool, init_db_pool
from app.routes import auth, patients, sync


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_pool()
    yield
    close_db_pool()


app = FastAPI(title="NoteMD API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(sync.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}

@app.get("/")
def root():
    return {"status": "ok", "message": "NoteMD API is running"}
