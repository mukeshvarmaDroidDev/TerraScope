"""Used by every test: keep test files away from real downloads and pictures."""
import pytest
import streamlit as st

from config import settings
from modules.integration import imagery
from modules.visualization import images


@pytest.fixture(autouse=True)
def separate_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(images, "PICTURE_DIR", tmp_path / "pictures")
    monkeypatch.setattr(imagery, "newest_image", lambda bbox: None)  # no internet in tests
    st.cache_data.clear()
