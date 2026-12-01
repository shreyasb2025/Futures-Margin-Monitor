from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import ContractOut, PriceIn
from app.seed import reset_database
from app.services import portfolio
from app.services.auth import require_api_user, require_risk_manager

router = APIRouter(prefix="/api", tags=["contracts"])


@router.get("/contracts", response_model=list[ContractOut])
def get_contracts(_: User = Depends(require_api_user), db: Session = Depends(get_db)):
    return portfolio.list_contracts(db)


@router.post("/contracts/{symbol}/price", response_model=ContractOut)
def update_price(
    symbol: str,
    body: PriceIn,
    _: User = Depends(require_risk_manager),
    db: Session = Depends(get_db),
):
    return portfolio.set_price(db, symbol, body.price)


@router.post("/admin/reset")
def admin_reset(_: User = Depends(require_risk_manager), db: Session = Depends(get_db)):
    reset_database(db)
    return {"status": "reset"}
