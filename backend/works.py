"""Book adaptations, album editions and composer filmographies."""

from typing import Annotated

from fastapi import APIRouter, Query

from backend.listing import Page, listing
from backend.models import (
    Album, AlbumDetail, Artist, ArtistDetail, Author, AuthorDetail, Book, BookDetail,
    Edition, Movie, Recording, Release, ReleaseDetail, Track,
)
from backend.queries import AlbumParams, BookParams, NameParams
from backend.storage import DB, fields, one, related, resolve

router = APIRouter(tags=["Kitaplar ve müzik"])


def _links(db: DB, links: str, where: dict, key: str, target: str, model: type) -> tuple[list, bool]:
    rows, more = related(db, links, where, key)
    index = resolve(db, target, {r[key] for r in rows}, model)
    return [index[r[key]] for r in rows], more


@router.get("/books", summary="Eserleri listele")
def books(db: DB, params: Annotated[BookParams, Query()]) -> Page[Book]:
    where = {}
    if params.kind:
        where["kind"] = params.kind
    if params.year:
        where["first_publish_year"] = params.year
    return listing(db, "books", Book, params, where=where)


@router.get("/books/{book_id}", summary="Eseri, yazarlarını, uyarlamalarını ve baskılarını getir")
def book(book_id: str, db: DB) -> BookDetail:
    row = one(db, "books", book_id, Book)
    where = {"book_id": row["_id"]}
    authors, a = _links(db, "book_authorships", where, "author_id", "authors", Author)
    movies, b = _links(db, "movie_book_relations", where, "movie_id", "movies", Movie)
    editions, c = related(db, "book_editions", where, *fields(Edition))
    return BookDetail(**row, authors=authors, movies=movies, editions=editions, truncated=a or b or c)


@router.get("/authors", summary="Yazarları listele")
def authors(db: DB, params: Annotated[NameParams, Query()]) -> Page[Author]:
    return listing(db, "authors", Author, params)


@router.get("/authors/{author_id}", summary="Yazar ve eserlerini getir")
def author(author_id: str, db: DB) -> AuthorDetail:
    row = one(db, "authors", author_id, Author)
    works, more = _links(db, "book_authorships", {"author_id": row["_id"]},
                         "book_id", "books", Book)
    return AuthorDetail(**row, books=works, truncated=more)


@router.get("/soundtracks", summary="Film müziği albümlerini listele")
def soundtracks(db: DB, params: Annotated[AlbumParams, Query()]) -> Page[Album]:
    return listing(db, "soundtracks", Album, params)


@router.get("/soundtracks/{soundtrack_id}", summary="Albümü, filmlerini ve baskılarını getir")
def soundtrack(soundtrack_id: str, db: DB) -> AlbumDetail:
    row = one(db, "soundtracks", soundtrack_id, Album)
    where = {"soundtrack_id": row["_id"]}
    films, a = _links(db, "movie_soundtrack_relations", where, "movie_id", "movies", Movie)
    releases, b = related(db, "soundtrack_releases", where, *fields(Release))
    return AlbumDetail(**row, movies=films, releases=releases, truncated=a or b)


@router.get("/releases/{release_id}", summary="Albüm baskısındaki parça sırasını getir")
def release(release_id: str, db: DB) -> ReleaseDetail:
    row = one(db, "soundtrack_releases", release_id, Release)
    rows, more = related(db, "tracks", {"release_id": row["_id"]}, "disc_number",
                         "track_number", "sequence", "recording_id", order="sequence")
    index = resolve(db, "recordings", {r["recording_id"] for r in rows}, Recording)
    tracks = [Track(**r, recording=index[r["recording_id"]]) for r in rows]
    return ReleaseDetail(**row, tracks=tracks, truncated=more)


@router.get("/artists", summary="Müzik sanatçılarını listele")
def artists(db: DB, params: Annotated[NameParams, Query()]) -> Page[Artist]:
    return listing(db, "artists", Artist, params)


@router.get("/artists/{artist_id}", summary="Sanatçının bestelerini ve kayıtlarını getir")
def artist(artist_id: str, db: DB) -> ArtistDetail:
    row = one(db, "artists", artist_id, Artist)
    where = {"artist_id": row["_id"], "relation_type": "composer"}
    films, a = _links(db, "movie_soundtrack_relations", where, "movie_id", "movies", Movie)
    recordings, b = related(db, "recordings", {"artist_ids": row["_id"]}, *fields(Recording))
    return ArtistDetail(**row, composed_for=films, recordings=recordings, truncated=a or b)
