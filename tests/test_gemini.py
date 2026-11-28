import pytest

from app.providers.gemini import is_temporary_status


@pytest.mark.parametrize("code", [500, 503, 504])
def test_server_failures_are_temporary(code):
    assert is_temporary_status(code)


@pytest.mark.parametrize("code", [400, 401, 403, 404, 429, None])
def test_other_codes_are_not_temporary(code):
    assert not is_temporary_status(code)