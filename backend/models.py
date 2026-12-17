"""Public allowlists for CineNexus responses. Storage metadata stays private."""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

Identifier = Annotated[str, BeforeValidator(str)]


class Entity(BaseModel):
    id: Identifier = Field(validation_alias="_id")
    wikidata_id: str | None = None


class Ratings(BaseModel):
    imdb_rating: float | None = None
    imdb_vote_count: int | None = None
    tmdb_rating: float | None = None
    tmdb_vote_count: int | None = None


class Movie(Entity):
    title: str
    original_title: str | None = None
    tmdb_id: int | None = None
    imdb_id: str | None = None
    release_year: int | None = None
    runtime_minutes: int | None = None
    original_language: str | None = None
    genres: list[str] = Field(default_factory=list)
    production_countries: list[str] = Field(default_factory=list)
    ratings: Ratings | None = None


class Person(Entity):
    name: str
    tmdb_id: int | None = None
    imdb_id: str | None = None
    known_for_department: str | None = None


class Book(Entity):
    title: str
    first_publish_year: int | None = None
    kind: str | None = None
    open_library_id: str | None = None


class Album(Entity):
    title: str
    musicbrainz_release_group_id: str | None = None


class Artist(Entity):
    name: str
    musicbrainz_artist_id: str


class Recording(Entity):
    title: str
    duration_ms: int | None = None
    musicbrainz_recording_id: str


class Role(BaseModel):
    role: str
    job: str | None = None
    department: str | None = None
    character: str | None = None
    cast_order: int | None = None


class Credit(Role):
    person: Person


class MusicLink(BaseModel):
    relation_type: str
    soundtrack: Album | None = None
    recording: Recording | None = None
    person: Person | None = None
    artist: Artist | None = None
    composer_qid: str | None = None


class FilmInfo(Movie):
    overview: str | None = None
    tagline: str | None = None


class MovieDetail(FilmInfo):
    credits: list[Credit]
    books: list[Book]
    music: list[MusicLink]
    truncated: bool


class FilmCredit(Role):
    movie: Movie


class Profile(Person):
    original_name: str | None = None
    biography: str | None = None
    place_of_birth: str | None = None


class PersonDetail(Profile):
    credits: list[FilmCredit]
    truncated: bool


class Author(Entity):
    name: str
    open_library_id: str | None = None


class Edition(Entity):
    title: str
    open_library_edition_id: str
    isbn13: list[str] = Field(default_factory=list)
    published_date: str | None = None


class BookDetail(Book):
    authors: list[Author]
    movies: list[Movie]
    editions: list[Edition]
    truncated: bool


class AuthorDetail(Author):
    books: list[Book]
    truncated: bool


class Release(Entity):
    title: str
    musicbrainz_release_id: str
    release_date: str | None = None


class AlbumDetail(Album):
    releases: list[Release]
    movies: list[Movie]
    truncated: bool


class ArtistDetail(Artist):
    composed_for: list[Movie]
    recordings: list[Recording]
    truncated: bool


class Track(BaseModel):
    disc_number: int | None = None
    track_number: int | None = None
    sequence: int
    recording: Recording


class ReleaseDetail(Release):
    tracks: list[Track]
    truncated: bool
