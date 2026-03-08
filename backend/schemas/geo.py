from pydantic import BaseModel, Field


class GeoRuleCreate(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)
    country_name: str = Field(min_length=1, max_length=64)
    action: str = Field(default="block")
    site_id: int | None = None
    enabled: bool = True
    remark: str | None = Field(default=None, max_length=255)


class GeoRuleUpdate(BaseModel):
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    country_name: str | None = Field(default=None, min_length=1, max_length=64)
    action: str | None = None
    site_id: int | None = None
    enabled: bool | None = None
    remark: str | None = Field(default=None, max_length=255)
