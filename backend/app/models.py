"""The shape of the data that the website sends to the API."""
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator

FIRST_IMAGE = date(2017, 3, 28)  # first day of the Sentinel-2 collection we use
Position = tuple[float, float]


def check_ring(ring: list[Position]) -> list[Position]:
    if len(ring) < 4 or ring[0] != ring[-1]:
        raise ValueError("The shape must be closed and have at least 3 corners.")
    if any(abs(lon) > 180 or abs(lat) > 85 for lon, lat in ring):
        raise ValueError("Longitude must be -180 to 180 and latitude -85 to 85.")
    return ring


Ring = Annotated[list[Position], Field(max_length=5000), AfterValidator(check_ring)]


class Area(BaseModel):
    """A drawn shape in GeoJSON format."""
    type: Literal["Polygon"]
    coordinates: list[Ring] = Field(min_length=1, max_length=1)


class Period(BaseModel):
    start: date
    end: date


class HistoryRequest(BaseModel):
    area: Area


class AnalysisRequest(BaseModel):
    area: Area
    before: Period
    after: Period

    @model_validator(mode="after")
    def check_order(self):
        days = [self.before.start, self.before.end, self.after.start, self.after.end]
        if days != sorted(days) or self.before.end == self.after.start:
            raise ValueError("The Before period must end before the After period starts.")
        if days[0] < FIRST_IMAGE or days[-1] > date.today():
            raise ValueError(f"Satellite images are available from {FIRST_IMAGE:%d %B %Y} until today.")
        return self