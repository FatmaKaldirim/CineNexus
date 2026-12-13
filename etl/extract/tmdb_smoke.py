"""Bounded, read-only TMDb integration checks with safe result summaries."""

from __future__ import annotations

from typing import TYPE_CHECKING

from etl.clients.tmdb_client import JSONObject, is_tmdb_id
from etl.utils.exceptions import (
    APIConnectionError,
    APIError,
    APIRetryExhaustedError,
    APITimeoutError,
    ConfigurationError,
    DataValidationError,
)

if TYPE_CHECKING:
    from etl.extract.tmdb_extractor import ExtractionIssue, TMDbExtractor

_INTERSTELLAR_ID = 157336
_INTERSTELLAR_IMDB_ID = "tt0816692"
_DUNE_IMDB_ID = "tt1160419"


def _title_matches(item: JSONObject, title: str) -> bool:
    return any(
        isinstance(value := item.get(key), str)
        and value.strip().casefold() == title.casefold()
        for key in ("title", "original_title")
    )


def _dune_2021(item: JSONObject) -> bool:
    released = item.get("release_date")
    return (
        _title_matches(item, "Dune")
        and isinstance(released, str)
        and released.startswith("2021-")
    )


def _issues_summary(issues: list[ExtractionIssue]) -> list[dict[str, object]]:
    return [
        {
            "category": issue["category"],
            "error_type": issue["error_type"],
            "http_status": issue["status_code"],
            "attempts": issue["attempts"],
            "retry_after": issue["retry_after"],
        }
        for issue in issues
    ]


def _halt_reason(
    stop_reason: str | None, issues: list[ExtractionIssue]
) -> str | None:
    if stop_reason:
        return stop_reason
    if any(issue["error_type"] in {
        "APIConnectionError", "APITimeoutError",
    } for issue in issues):
        return "connection_unavailable"
    return None


def _api_failure(error: APIError) -> dict[str, object]:
    halt = None
    if error.status_code in {401, 403}:
        halt = "authentication"
    elif isinstance(error, APIRetryExhaustedError):
        halt = "retry_deferred" if error.deferred else "retry_exhausted"
    elif isinstance(error, (APIConnectionError, APITimeoutError)):
        halt = "connection_unavailable"
    elif error.status_code == 429:
        halt = "rate_limited"
    # The counter is measured independently of the error response or body.
    return {
        "status": "failed",
        "error_type": type(error).__name__,
        "http_status": error.status_code,
        "stop_reason": halt,
    }


class _LiveChecks:
    """Keep only the cross-check inputs between verification steps."""

    def __init__(self, extractor: TMDbExtractor) -> None:
        self.extractor = extractor
        self.client = extractor.client
        self.interstellar_credits: JSONObject | None = None
        self.dune_id: int | None = None

    def interstellar(self) -> dict[str, object]:
        record = self.extractor.extract_movie(
            _INTERSTELLAR_ID,
            categories=(
                "credits", "external_ids", "videos", "watch_providers"
            ),
            use_append_to_response=True,
        )
        data = record["data"]
        self.interstellar_credits = data.get("credits")
        if record["status"] != "success":
            return {
                "status": record["status"],
                "source_id": _INTERSTELLAR_ID,
                "categories": sorted(data),
                "issues": _issues_summary(record["errors"]),
                "stop_reason": _halt_reason(
                    record["stop_reason"], record["errors"]
                ),
            }

        details = data["details"]
        if not _title_matches(details, "Interstellar") or (
            data["external_ids"].get("imdb_id") != _INTERSTELLAR_IMDB_ID
        ):
            raise DataValidationError("Interstellar identity mismatch.")

        genres = details.get("genres")
        if not isinstance(genres, list):
            raise DataValidationError("Interstellar genres were unavailable.")
        if not all(
            type(value := details.get(field)) is int and value >= 0
            for field in ("budget", "revenue")
        ):
            raise DataValidationError("Invalid Interstellar financial fields.")
        poster = self.client.build_image_url(details.get("poster_path"))
        return {
            "status": "success",
            "source_id": _INTERSTELLAR_ID,
            "imdb_id": _INTERSTELLAR_IMDB_ID,
            "categories": sorted(data),
            "genre_count": len(genres),
            "budget_and_revenue_present": True,
            "poster_url_available": poster is not None,
            "video_count": len(data["videos"]["results"]),
            "provider_market_count": len(data["watch_providers"]["results"]),
        }

    def dune(self) -> dict[str, object]:
        search = self.client.search_movies("Dune", year=2021, language="en-US")
        candidates = [row for row in search["results"] if _dune_2021(row)]
        # Check only a few exact year/title candidates from the first page.
        for candidate in candidates[:3]:
            movie_id = candidate["id"]
            movie = self.client.get_movie_details(
                movie_id, language="en-US",
                append_to_response=("external_ids",),
            )
            external = movie.get("external_ids")
            if not isinstance(external, dict) or "imdb_id" not in external:
                external = self.client.get_movie_external_ids(movie_id)
            if external.get("imdb_id") != _DUNE_IMDB_ID:
                continue
            if not _dune_2021(movie):
                raise DataValidationError("Dune title or year mismatch.")
            self.dune_id = movie_id

            collection_ref = movie.get("belongs_to_collection")
            collection_id = None
            if collection_ref is not None:
                if not isinstance(collection_ref, dict) or not is_tmdb_id(
                    collection_ref.get("id")
                ):
                    raise DataValidationError("Invalid Dune collection ID.")
                collection_id = collection_ref["id"]
                collection = self.client.get_collection_details(
                    collection_id, language="en-US"
                )
                if not any(
                    part.get("id") == movie_id for part in collection["parts"]
                ):
                    raise DataValidationError(
                        "Dune is absent from its series."
                    )
            return {
                "status": "success", "source_id": movie_id, "year": 2021,
                "imdb_id": _DUNE_IMDB_ID, "collection_id": collection_id,
            }
        raise DataValidationError("Dune (2021) IMDb ID could not be verified.")

    def person(self) -> dict[str, object]:
        credits = self.interstellar_credits
        film_id = _INTERSTELLAR_ID
        if credits is None and self.dune_id is not None:
            film_id = self.dune_id
            credits = self.client.get_movie_credits(film_id)
        if credits is None:
            return {"status": "skipped", "reason": "No verified film credits."}

        directors = [
            row for row in credits["crew"] if row.get("job") == "Director"
        ]
        candidates = [*directors, *credits["cast"]]
        person_id = next(
            (row["id"] for row in candidates if is_tmdb_id(row.get("id"))),
            None,
        )
        if person_id is None:
            raise DataValidationError("Credits contained no usable person ID.")
        person = self.client.get_person_details(person_id)
        filmography = self.client.get_person_movie_credits(person_id)
        external = self.client.get_person_external_ids(person_id)
        name = person.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataValidationError("Person details contained no name.")
        return {
            "status": "success", "source_id": person_id,
            "credits_movie_id": film_id,
            "cast_credit_count": len(filmography["cast"]),
            "crew_credit_count": len(filmography["crew"]),
            "imdb_id_present": bool(external.get("imdb_id")),
        }

    def pagination(self) -> dict[str, object]:
        result = self.extractor.extract_popular_movies(
            max_pages=2, max_results=24
        )
        summary = result["summary"]
        if summary["status"] != "completed":
            return {
                "status": "failed",
                "pages_collected": summary["pages_collected"],
                "issues": _issues_summary(summary["errors"]),
                "stop_reason": _halt_reason(
                    summary["stop_reason"], summary["errors"]
                ),
            }

        pages, ids = result["pages"], result["movie_ids"]
        if not pages or not ids or len(ids) != len(set(ids)):
            raise DataValidationError("Unexpected TMDb pagination result.")
        return {
            "status": "success",
            "pages": [page["data"]["page"] for page in pages],
            "selected_movies": len(ids),
        }


def verify_tmdb(extractor: TMDbExtractor) -> dict[str, dict[str, object]]:
    """Run the four live checks sequentially on a budgeted client."""
    runner = _LiveChecks(extractor)
    checks = {}
    stop = None
    for name, check in (
        ("interstellar", runner.interstellar),
        ("dune", runner.dune),
        ("person", runner.person),
        ("pagination", runner.pagination),
    ):
        if stop is not None:
            checks[name] = {"status": "skipped", "reason": stop}
            continue
        try:
            outcome = check()
        except APIError as error:
            outcome = _api_failure(error)
        except ConfigurationError:
            outcome = {
                "status": "failed",
                "stop_reason": "http_budget_or_configuration",
            }
        except DataValidationError as error:
            outcome = {"status": "failed", "reason": str(error)}
        checks[name] = outcome
        stop = outcome.get("stop_reason")
    return checks
