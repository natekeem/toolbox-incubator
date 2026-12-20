from typing import Literal
import regex
from pydantic import BaseModel, Field, ConfigDict, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Rule(Strict):
    id: str = Field(min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9_.-]+$')
    type: Literal['keyword','regex','context','semantic']
    category: str = Field(min_length=1,max_length=80)
    values: list[str] = Field(default_factory=list,max_length=100)
    pattern: str = Field(default='',max_length=512)
    instruction: str = Field(default='',max_length=2000)
    positive_examples: list[str] = Field(default_factory=list,max_length=10)
    negative_examples: list[str] = Field(default_factory=list,max_length=10)
    @model_validator(mode='after')
    def validate_rule(self):
        if any(not v.strip() or len(v)>512 for v in self.values): raise ValueError('invalid keyword')
        if self.type in ('keyword','context') and not self.values: raise ValueError('values required')
        if self.type == 'regex':
            if not self.pattern: raise ValueError('pattern required')
            try:
                regex.compile(self.pattern)
            except regex.error:
                raise ValueError('invalid regular expression') from None
        if self.type=='semantic' and not self.instruction.strip(): raise ValueError('instruction required')
        if any(len(v)>512 for v in self.positive_examples+self.negative_examples): raise ValueError('example too long')
        return self

class Policy(Strict):
    version: Literal['1.0']='1.0'
    rules: list[Rule] = Field(default_factory=list,max_length=50)
    enable_text_llm: bool=True
    enable_vision_llm: bool=False
    padding_px: int=Field(default=4,ge=0,le=50)
    @model_validator(mode='after')
    def unique(self):
        if len({r.id for r in self.rules})!=len(self.rules): raise ValueError('duplicate rule IDs')
        if any(r.id.startswith('builtin.') for r in self.rules): raise ValueError('reserved rule ID')
        return self

class Block(Strict):
    id: int
    text: str
    bbox: tuple[int,int,int,int]
    confidence: float=Field(ge=0,le=1)
    polygon: list[tuple[float, float]] | None = None
    word_boxes: list[tuple[int, int, int, int]] = Field(default_factory=list, exclude=True)
    word_texts: list[str | None] = Field(default_factory=list, exclude=True)

class Region(Strict):
    id: str
    bbox: tuple[int,int,int,int]
    category: str
    sources: list[str]
    rule_ids: list[str]=Field(default_factory=list)
    block_group: int | None = None
    ocr_confidence: float | None = None
    coverage: Literal['ocr_block', 'vision_box', 'code_box'] = 'ocr_block'
    polygon: list[tuple[float, float]] | None = None
    mandatory: bool = False
    confidence_type: str | None = None
    confidence_score: float | None = None

class Selection(Strict):
    block_id: int | None = Field(default=None, strict=True, gt=0)
    bbox: tuple[int, int, int, int] | None = None
    rule_id: str

    @model_validator(mode='after')
    def one_coordinate_reference(self):
        if (self.block_id is None) == (self.bbox is None):
            raise ValueError('one coordinate reference required')
        return self

class Selections(Strict):
    detections: list[Selection]=Field(max_length=2000)


class DetectionSettings(Strict):
    mode: Literal['legacy', 'fast', 'balanced', 'semantic'] = 'legacy'
    sensitivity: Literal['low', 'normal', 'high'] = 'normal'
    vision: bool = False
    medical_layout: bool = False
    codes: bool = False
    include_ocr_text: bool = False
    crop: tuple[int, int, int, int] | None = None
