"""Used by every test: keep test files away from real downloads and pictures."""
import pytest
import streamlit as st

from config import settings
from modules.visualization import images


@pytest.fixture(autouse=True)
def separate_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(images, "PICTURE_DIR", tmp_path / "pictures")
    st.cache_data.clear()
