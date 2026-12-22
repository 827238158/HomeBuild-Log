import pytest

from tests.runtime import resources


@pytest.fixture(autouse=True)
def release_test_resources():
    with resources:
        yield
