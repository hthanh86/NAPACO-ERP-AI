"""GET-only "Cần bổ sung" list. Register with app.include_router(pending_router)."""
from datetime import date
from fastapi import APIRouter,Depends,Query,HTTPException
from fastapi.responses import FileResponse
from app.core.database import get_db
from app.core.paths import FRONTEND_ROOT
from app.modules.production.sample_api import viewer
from app.modules.production import pending_service as service
from app.modules.production.pending_schemas import PendingPage,PendingType

router=APIRouter()


@router.get('/production/pending')
def page(user=Depends(viewer)):
    return FileResponse(FRONTEND_ROOT/'production/pending.html')


@router.get('/api/production/pending-evidence',response_model=PendingPage)
def listing(type:PendingType|None=None,from_:date|None=Query(None,alias='from'),to:date|None=None,
        page:int=Query(1,ge=1,le=100000),size:int=Query(25,ge=1,le=100),user=Depends(viewer),db=Depends(get_db)):
    if from_ and to and from_>to:raise HTTPException(422,'Từ ngày phải không sau đến ngày.')
    return service.pending(db,kinds=[type] if type else None,start=from_,end=to,page=page,size=size)
