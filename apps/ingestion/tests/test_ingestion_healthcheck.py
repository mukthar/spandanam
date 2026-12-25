from spandanam_ingestion import healthcheck


def test_healthcheck_passes_with_database(capsys):
    assert healthcheck.main() == 0
    assert "database ok" in capsys.readouterr().out

