from fastapi import FastAPI

# Stub service: a placeholder for where decisioning logic moves once the
# rest/business-logic split becomes real, not just a networking exercise.
app = FastAPI()


@app.get("/internal/health")
async def health():
    return {"status": "ok", "service": "business-logic"}
