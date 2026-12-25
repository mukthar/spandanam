"""The source registry: loads and validates config/sources.yaml (SP-010)."""
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, ValidationInfo, field_validator

from app.core.config import get_ingestion_settings
from spandanam_ingestion.errors import SourceConfigError
from spandanam_ingestion.net_guard import check_url


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=80)]
    name: Annotated[str, Field(min_length=1, max_length=255)]
    feed_url: str
    website_url: str | None = None
    language: Annotated[str, Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,6})?$", max_length=10)] | None = None
    enabled: Annotated[bool, Field(strict=True)] = True

    @field_validator("feed_url", "website_url")
    @classmethod
    def public_http_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is not None:
            check_url(value, allow_loopback=bool((info.context or {}).get("allow_loopback")))
        return value


def load_sources(path: Path | None = None) -> list[SourceConfig]:
    """Every configured source, or a SourceConfigError that lists all the problems at once."""
    settings = get_ingestion_settings()
    path = path or settings.sources_file
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise SourceConfigError(f"Cannot read {path}: {type(exc).__name__}") from exc
    except yaml.YAMLError as exc:
        raise SourceConfigError(f"{path} is not valid YAML: {exc}") from exc

    if not isinstance(data, dict) or set(data) != {"sources"} or not isinstance(data["sources"], list):
        raise SourceConfigError(f"{path} must contain exactly one key, 'sources', holding a list")
    if not data["sources"]:
        raise SourceConfigError(f"{path} lists no sources")

    sources: list[SourceConfig] = []
    problems: list[str] = []
    for number, entry in enumerate(data["sources"], start=1):
        label = f"source {number}"
        if isinstance(entry, dict) and entry.get("id"):
            label += f" ({entry['id']})"
        try:
            sources.append(SourceConfig.model_validate(
                entry, context={"allow_loopback": settings.allow_loopback}))
        except ValidationError as exc:
            for err in exc.errors(include_url=False, include_input=False):
                field = ".".join(str(part) for part in err["loc"]) or "entry"
                problems.append(f"{label}: {field}: {err['msg'].removeprefix('Value error, ')}")
    for field in ("id", "feed_url"):
        seen: set[str] = set()
        for source in sources:
            value = getattr(source, field)
            if value in seen:
                problems.append(f"duplicate {field}: {value}")
            seen.add(value)
    if problems:
        raise SourceConfigError(f"Invalid {path}:\n  - " + "\n  - ".join(problems))
    return sources
