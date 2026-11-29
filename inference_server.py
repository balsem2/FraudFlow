
import hashlib
import os
from pathlib import Path

import joblib
import pandas as pd
import uvicorn

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.concurrency import run_in_threadpool

from fraudflow.model import features


MODEL_PATH = Path(
    os.environ.get(
        "MODEL_PATH",
        "/opt/ml/model/model.joblib"
    )
)

artifact = joblib.load(MODEL_PATH)

pipeline = artifact["pipeline"]
threshold = float(artifact["threshold"])

model_version = hashlib.sha256(
    MODEL_PATH.read_bytes()
).hexdigest()[:12]


def predict(transaction):
    clean = features(pd.DataFrame([transaction]))

    score = float(
        pipeline.predict_proba(clean)[0, 1]
    )

    return {
        "risk_score": score,
        "threshold": threshold,
        "alert": score >= threshold,
        "model_version": model_version
    }


async def ping(request):
    return JSONResponse({"status": "healthy"})


async def invocations(request: Request):
    try:
        transaction = await request.json()

        if not isinstance(transaction, dict):
            raise ValueError("Expected a JSON object")

        result = await run_in_threadpool(
            predict, transaction
        )

        return JSONResponse(result)

    except (ValueError, TypeError):
        return JSONResponse(
            {"error": "Invalid transaction"},
            status_code=400
        )

    except Exception:
        return JSONResponse(
            {"error": "Inference failed"},
            status_code=500
        )


app = Starlette(routes=[
    Route("/ping", ping, methods=["GET", "POST"]),
    Route("/invocations", invocations, methods=["POST"])
])


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8080,
        access_log=False
    )
