import re
from datetime import UTC, date, datetime
from math import isfinite
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(pattern=r"^[a-z_][a-z0-9_]*$", max_length=63)]
Severity = Literal["warn", "error"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Column(Strict):
    type: Literal["string", "int", "float", "bool", "date", "timestamp"]
    nullable: bool = False
    unique: bool = False
    severity: Severity = "error"
    min: float | None = None
    max: float | None = None
    max_length: int | None = Field(None, ge=0)
    regex: str | None = None
    allowed: list[str | int | float | bool] | None = None
    not_in_future: bool = False

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min exceeds max")
        if (self.min is not None or self.max is not None) and self.type not in (
            "int",
            "float",
        ):
            raise ValueError("range needs number")
        if self.not_in_future and self.type not in ("date", "timestamp"):
            raise ValueError("expected temporal type")
        if self.regex is not None:
            try:
                re.compile(self.regex)
            except re.error as e:
                raise ValueError(str(e)) from e
        for v in self.allowed or []:
            if type(v) not in {
                "int": (int,),
                "float": (int, float),
                "bool": (bool,),
            }.get(self.type, (str,)):
                raise ValueError("wrong allowed type")
            parse(self.type, str(v))
        return self


def parse(kind: str, s: str) -> object:
    if kind == "int" and re.fullmatch("[+-]?[0-9]+", s):
        number = int(s)
        if not -(2**63) <= number < 2**63:
            raise ValueError("outside PostgreSQL bigint range")
        return number
    if kind == "float" and "_" not in s and isfinite(float(s)):
        return float(s)
    if kind == "string":
        return s
    if kind == "bool" and s.lower() in ("true", "false", "0", "1"):
        return s.lower() in ("true", "1")
    if kind == "date" and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
        return date.fromisoformat(s)
    if kind == "timestamp" and "T" in s:
        t = datetime.fromisoformat(s)
        return t.astimezone(UTC) if t.tzinfo else t.replace(tzinfo=UTC)
    raise ValueError("invalid " + kind)


class Freshness(Strict):
    column: Name
    max_age_hours: float = Field(gt=0)
    severity: Severity = "error"


class Contract(Strict):
    table: Name
    version: str = Field(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
    owner: str = Field(min_length=1)
    description: str = ""
    primary_key: list[Name] = Field(min_length=1)
    min_rows: int = Field(0, ge=0)
    freshness: Freshness | None = None
    columns: dict[Name, Column]

    @model_validator(mode="after")
    def valid(self) -> Self:
        for k in self.primary_key:
            if (
                k not in self.columns
                or self.columns[k].nullable
                or self.columns[k].severity == "warn"
            ):
                raise ValueError("invalid required primary key " + k)
        f = self.freshness
        if f and (
            f.column not in self.columns
            or self.columns[f.column].type not in ("date", "timestamp")
        ):
            raise ValueError("invalid freshness column")
        return self


class Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        data = super().construct_mapping(node, deep)
        if len(data) != len(node.value):
            raise ValueError(f"duplicate YAML key near line {node.start_mark.line + 1}")
        return data


def load(path: Path) -> Contract:
    return loads(path.read_text(encoding="utf8"))


def loads(content: str) -> Contract:
    try:
        return Contract.model_validate(yaml.load(content, Loader=Loader))
    except yaml.YAMLError as e:
        raise ValueError(str(e)) from e
