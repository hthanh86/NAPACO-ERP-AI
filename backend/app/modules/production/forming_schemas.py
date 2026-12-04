"""Machine-first diary input; no second journal or material ledger."""
from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import Field,field_validator,model_validator
from app.modules.materials.inventory.allocation_schemas import round_2
from app.modules.production.run_schemas import ShiftInput
from app.modules.production.planning_schemas import Key,Input


class QCReference(Input):
    qc_id:Key
    version:int=Field(ge=1,strict=True)


class TimeInterval(Input):
    kind:Literal['setup','lunch','break']
    start:datetime
    end:datetime

    @model_validator(mode='after')
    def ordered(self):
        if not self.start.tzinfo or not self.end.tzinfo:raise ValueError('Thời gian của dòng setup/nghỉ cần múi giờ, ví dụ +07:00.')
        if self.end<=self.start:raise ValueError('Dòng setup/nghỉ: giờ kết thúc phải sau giờ bắt đầu.')
        return self


class FormingInput(ShiftInput):
    machine_id:Key
    assignment_id:Key
    setup_id:Key|None=None
    episode_version:int|None=Field(None,ge=1,strict=True)
    source_hash:str=Field(pattern=r'^[a-f0-9]{64}$')
    note:str=Field(default='',max_length=2000)
    episode_action:Literal['continue','close']='continue'
    edit_reason:str=Field(default='',max_length=2000)
    qc_evidence:list[QCReference]=Field(default_factory=list,max_length=3)
    time_intervals:list[TimeInterval]=Field(default_factory=list,max_length=20)

    @field_validator('seconds_per_cycle','pull_mm',mode='after')
    @classmethod
    def two_decimals(cls,value):
        if value is None:return value
        rounded=float(round_2(value))
        if rounded<=0:raise ValueError('Giá trị phải lớn hơn 0 sau khi làm tròn 2 chữ số thập phân.')
        return rounded

    @field_validator('sheet_weight_kg',mode='after')
    @classmethod
    def whole_grams(cls,value):
        # Giao diện nhập gram (tối đa 2 chữ số thập phân); API giữ kg = gram/1000.
        if value is None:return value
        grams=round_2(Decimal(str(value))*1000)
        if grams<=0:raise ValueError('Khối lượng bìa phải lớn hơn 0 gram sau khi làm tròn 2 chữ số thập phân.')
        return float(grams/1000)

    @model_validator(mode='after')
    def intervals_inside_and_apart(self):
        previous_end=None
        for row in sorted(self.time_intervals,key=lambda r:(r.start,r.end)):
            if row.start<self.start or row.end>self.end:raise ValueError('Dòng setup/nghỉ phải nằm trong khoảng bắt đầu - kết thúc của nhật ký.')
            if previous_end is not None and row.start<previous_end:raise ValueError('Các dòng setup/nghỉ không được chồng nhau.')
            previous_end=row.end
        return self


class EvidenceInput(Input):
    run_version:int=Field(ge=1,strict=True)
    machine_id:Key
    assignment_id:Key
    setup_id:Key|None=None
