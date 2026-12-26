import pytest

from app.core import config
from ingestion_support import ingestion_env  # noqa: F401
from spandanam_ingestion.errors import SourceConfigError
from spandanam_ingestion.sources import load_sources

VALID = "{id: one, name: One, feed_url: 'https://one.example/rss', language: ml}"


def load(tmp_path, text):
    path = tmp_path / "sources.yaml"
    path.write_text(text, encoding="utf-8")
    return load_sources(path)


def test_shipped_file_has_ten_sources_on_and_the_two_that_refuse_automated_readers_off():
    sources = load_sources()
    assert {s.id for s in sources if not s.enabled} == {"madhyamam", "oneindia_malayalam"}
    assert sum(s.enabled for s in sources) == 10
    assert "മാധ്യമം" in [s.name for s in sources]


def test_valid_entry_gets_defaults(tmp_path):
    [source] = load(tmp_path, f"sources: [{VALID}]")
    assert (source.id, source.enabled, source.website_url) == ("one", True, None)


@pytest.mark.parametrize("url, reason", [
    ("ftp://one.example/rss", "http://"),
    ("file:///etc/passwd", "http://"),
    ("https://", "no host"),
    ("not a url", "http://"),
    ("http://[::1", "malformed"),
    ("https://one.example:99999999/rss", "malformed"),
    ("http://user:pw@one.example/rss", "credentials"),
    ("http://localhost/rss", "internal"),
    ("http://intranet/rss", "internal"),
    ("http://db.internal/rss", "internal"),
    ("http://127.0.0.1/rss", "internal"),
    ("http://10.0.0.8/rss", "internal"),
    ("http://169.254.169.254/latest", "internal"),
    ("http://[::1]/rss", "internal"),
    ("http://[::ffff:10.0.0.1]/rss", "internal"),
])
def test_bad_feed_urls_are_rejected(tmp_path, url, reason):
    with pytest.raises(SourceConfigError, match="feed_url") as err:
        load(tmp_path, f"sources: [{{id: one, name: One, feed_url: '{url}'}}]")
    assert reason in str(err.value)
    assert "pw" not in str(err.value)


def test_every_problem_is_reported_with_its_source(tmp_path):
    with pytest.raises(SourceConfigError) as err:
        load(tmp_path, f"""sources:
          - {VALID}
          - {VALID}
          - {{id: Bad Id, name: X, feed_url: 'https://x.example/rss'}}
          - {{id: typo, name: X, feed_url: 'https://y.example/rss', enabld: true}}
          - {{id: no_url, name: X}}
          - just text
        """)
    message = str(err.value)
    for expected in ("duplicate id: one", "duplicate feed_url", "source 3 (Bad Id): id",
                     "source 4 (typo): enabld", "source 5 (no_url): feed_url", "source 6: entry"):
        assert expected in message


@pytest.mark.parametrize("text", ["", "sources: []", "sources: {}", "feeds: []", "sources: [", "- a"])
def test_malformed_files_fail_clearly(tmp_path, text):
    with pytest.raises(SourceConfigError, match="sources.yaml"):
        load(tmp_path, text)


def test_missing_file_fails_clearly(tmp_path):
    with pytest.raises(SourceConfigError, match="Cannot read"):
        load_sources(tmp_path / "nope.yaml")


def test_loopback_override_works_only_in_tests(ingestion_env, tmp_path):  # noqa: F811
    text = "sources: [{id: one, name: One, feed_url: 'http://127.0.0.1:9/rss'}]"
    ingestion_env(INGESTION_ALLOW_LOOPBACK="true")
    assert load(tmp_path, text)
    with pytest.raises(SourceConfigError):  # still not a way into the private network
        load(tmp_path, text.replace("127.0.0.1", "10.0.0.1"))
    ingestion_env(APP_ENV="production", DATABASE_URL="postgresql+psycopg://h/d")
    with pytest.raises(config.SettingsError, match="INGESTION_ALLOW_LOOPBACK"):
        load(tmp_path, text)
