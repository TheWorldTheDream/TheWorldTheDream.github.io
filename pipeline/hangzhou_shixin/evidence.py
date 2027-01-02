"""Shared specification for a single audited landmark or supporting wing."""
from dataclasses import dataclass, field
import json
from pathlib import Path

PHOTOS = json.loads(Path(__file__).with_name('photographs.json').read_text(encoding='utf-8'))


@dataclass(frozen=True)
class Entry:
    oid: int | None
    id: str
    name: str
    en: str
    height: float
    floors: object
    rank: int | None
    make: object
    description: str
    description_en: str
    facts: list
    assumptions: list
    photos: dict
    urls: list
    night: str
    focus: tuple
    architect: str | None = None
    structure: str | None = None
    additional: dict = field(default_factory=dict)
    parts: tuple = ()
    independent: bool = True
    category: str = 'skyscraper'
    status: str = 'existing'
    part_heights: dict = field(default_factory=dict)
    estimated: bool = False
    city_grade: float | None = None
    district_grade: float | None = None
    # Preserve the date of the actual photographic audit across rebuilds.
    photo_review_date: str = '2027-01-01'

    @property
    def keys(self):
        if self.oid is None:
            if self.parts or self.part_heights:
                raise ValueError(f'{self.id}: site estimates cannot replace OSM features')
            return ()
        return tuple(map(str, (self.oid, *self.parts)))


def photo_list(data):
    return [dict(PHOTOS[key], observation=observation) for key, observation in data.items()]
