"""Safe, bounded query input shared by list and discovery routes."""

import re
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80,
                                        pattern=r"^[^\x00-\x1f\x7f]+$")]
SEARCH_FIELDS = {
    "movies": ("title", "original_title", "imdb_id", "wikidata_id"),
    "people": ("name", "original_name", "imdb_id", "wikidata_id"),
    "books": ("title", "open_library_id", "wikidata_id"),
    "authors": ("name", "open_library_id", "wikidata_id"),
    "soundtracks": ("title", "musicbrainz_release_group_id", "wikidata_id"),
    "artists": ("name", "musicbrainz_artist_id", "wikidata_id"),
}
TURKISH = {c: f"[{group}]" for group in ("cçCÇ", "gğGĞ", "iİIı", "oöOÖ", "sşSŞ", "uüUÜ")
           for c in group}


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(1, ge=1, le=10000)
    page_size: int = Field(20, ge=1, le=100)


class SearchParams(Params):
    q: Term
    kind: Literal["movies", "people", "books", "authors", "soundtracks", "artists"] | None = None


def match_text(collection: str, term: str) -> dict:
    """Escape operators. Fold composed and ASCII spellings of Turkish letters."""
    pattern = "".join(TURKISH.get(c, re.escape(c)) for c in normalize("NFC", term))
    return {"$or": [{key: {"$regex": pattern, "$options": "i"}}
                    for key in SEARCH_FIELDS[collection]]}


class ListParams(Params):
    sort: str
    q: Term | None = None
    order: Literal["asc", "desc"] = "asc"


class NameParams(ListParams):
    sort: Literal["name"] = "name"


class AlbumParams(ListParams):
    sort: Literal["title"] = "title"


class BookParams(ListParams):
    sort: Literal["title", "first_publish_year"] = "title"
    kind: Term | None = None
    year: int | None = Field(None, ge=1, le=9999)


class MovieParams(ListParams):
    sort: Literal["title", "release_year", "runtime_minutes", "imdb_rating",
                  "tmdb_rating", "imdb_vote_count", "featured"] = "title"
    year: int | None = Field(None, ge=1, le=9999)
    min_year: int | None = Field(None, ge=1, le=9999)
    max_year: int | None = Field(None, ge=1, le=9999)
    min_rating: float | None = Field(None, ge=0, le=10, description="En düşük IMDb puanı")
    actor_id: Term | None = None
    director_id: Term | None = None
    genre: Term | None = None
    language: str | None = Field(None, pattern="^[a-zA-Z]{2,3}$")
    country: str | None = Field(None, pattern="^[a-zA-Z]{2}$")

    @model_validator(mode="after")
    def check_range(self) -> "MovieParams":
        low, high = self.min_year or 1, self.max_year or 9999
        if low > high or (self.year and not low <= self.year <= high):
            raise ValueError("Geçersiz yıl aralığı")
        return self

    def filters(self) -> dict:
        where = {}
        if self.year:
            where["release_year"] = self.year
        elif self.min_year or self.max_year:
            where["release_year"] = {"$gte": self.min_year or 1, "$lte": self.max_year or 9999}
        if self.min_rating is not None:
            where["ratings.imdb_rating"] = {"$gte": self.min_rating}
        if self.genre:
            where["genres"] = {"$regex": "^" + re.escape(self.genre) + "$", "$options": "i"}
        if self.country:
            where["production_countries"] = self.country.upper()
        if self.language:
            where["original_language"] = self.language.lower()
        return where
