"""Local UI development only. Never use this entry point for grading or measurements."""

from contextlib import contextmanager

from app.api import create_app


@contextmanager
def load_fixture():
    yield lambda body: "[MOCK] UI test only. No model was loaded."


app = create_app(
    load_fixture, model_id="mock/ui-only", title="Talk Like Elon - MOCK UI TEST ONLY"
)
