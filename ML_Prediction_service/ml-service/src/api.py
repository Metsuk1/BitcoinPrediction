from fastapi import FastAPI, HTTPException

from .config import ConfigurationError
from .data_loader import DatabaseError
from .forecast import ModelNotAvailableError, forecast
from .garch_model import VolatilityError
from .preprocessing import DataUnavailableError


app = FastAPI(title="ml-service", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get(
    "/forecast",
    summary="Forecast next BTCUSDT 4h candle signal and price interval",
)
def get_forecast() -> dict:
    try:
        return forecast()
    except ModelNotAvailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DataUnavailableError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except VolatilityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
