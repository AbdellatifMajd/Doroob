from fastapi import FastAPI
from database import get_connection

app = FastAPI(title="Doroob VPR Service")


@app.get("/health")
def health():
    return {"status": "ok", "service": "vpr"}


@app.get("/references/count")
def count_references():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM reference_images")
            total = cursor.fetchone()[0]

    return {"total_references": total}