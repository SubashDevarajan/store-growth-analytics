import pytest
from streamlit.testing.v1 import AppTest

import app as app_module


@pytest.fixture(scope="module")
def app():
    return AppTest.from_file("../app.py", default_timeout=60).run()


@pytest.mark.parametrize("page", list(app_module.PAGES))
def test_every_page_opens_without_errors(app, page):
    app.segmented_control[0].set_value(page).run()
    assert not app.exception
    assert app.subheader


def test_funnel_filter_changes_the_numbers(app):
    app.segmented_control[0].set_value("Funnel").run()
    before = app.dataframe[0].value.visits.tolist()
    app.selectbox[0].set_value("Returning").run()
    after = app.dataframe[0].value.visits.tolist()
    assert not app.exception
    assert after[0] < before[0]
