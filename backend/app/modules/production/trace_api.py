"""Truy xuất ngược/xuôi (chỉ đọc). Register with app.include_router(trace_router)."""
from fastapi import APIRouter,Depends,Query
from fastapi.responses import FileResponse
from app.core.database import get_db
from app.core.paths import FRONTEND_ROOT
from app.modules.production.sample_api import viewer
from app.modules.production import trace_service as service

router=APIRouter()


@router.get('/production/trace')
def page(user=Depends(viewer)):
    return FileResponse(FRONTEND_ROOT/'production/trace.html')


@router.get('/api/production/trace/backward')
def backward(kind:str=Query(...,max_length=20),code:str=Query(...,min_length=1,max_length=200),user=Depends(viewer),db=Depends(get_db)):
    return service.backward(db,kind,code)


@router.get('/api/production/trace/forward')
def forward(lot:str=Query(...,min_length=1,max_length=200),user=Depends(viewer),db=Depends(get_db)):
    return service.forward(db,lot)
