"""Response models for the read-only "Cần bổ sung" (missing evidence) list."""
import datetime as dt
from typing import Literal
from pydantic import BaseModel,Field

PendingType=Literal['forming_no_sample','shift_no_journal','handover_no_photo','handover_no_actual_kg','film_receipt_no_photo']


class PendingItem(BaseModel):
    type:PendingType
    ref_id:str
    ref_label:str
    run_id:str|None=None
    date:dt.date|None=None
    missing:list[str]
    detail:str
    link:str


class PendingPage(BaseModel):
    items:list[PendingItem]
    total:int
    page:int
    size:int
    types:list[str]
    from_:dt.date|None=Field(None,alias='from')
    to:dt.date|None=None
