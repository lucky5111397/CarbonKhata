from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import audit, recommend, simulate, chat

app = FastAPI(
    title="CarbonLens AI API",
    description="Industrial Emission Leak-Point Detector and Circular Alternative Recommender",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(audit.router, prefix="/api")
app.include_router(recommend.router, prefix="/api")
app.include_router(simulate.router, prefix="/api")
app.include_router(chat.router, prefix="/api")

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "CarbonLens AI Backend", "version": "1.0.0"}

@app.get("/")
def root():
    return {
        "message": "CarbonLens AI : Industrial Emission Leak-Point Detector and Circular Recommender",
        "documentation": "/docs",
        "endpoints": ["/api/audit/calculate", "/api/audit/presets", "/api/recommend/generate", "/api/simulate/scenario"],
    }
