from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class FieldSpec(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    label: str = Field(min_length=1, max_length=80)
    type: Literal["string", "integer", "date"] = "string"
    required: bool = True
    # False means the field can never be shown on a share link.
    shareable: bool = True


class TemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    claim_fields: list[FieldSpec] = Field(min_length=1, max_length=30)
    evidence_required: bool = False

    @model_validator(mode="after")
    def _unique_keys(self):
        keys = [f.key for f in self.claim_fields]
        if len(keys) != len(set(keys)):
            raise ValueError("field keys must be unique")
        return self


class TemplateOut(BaseModel):
    id: UUID
    issuer_id: UUID | None
    name: str
    vc_type: str
    description: str | None
    claim_fields: list[FieldSpec]
    evidence_required: bool
    is_system: bool
