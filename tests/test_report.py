"""Tests for the PDF report. Run: python -m pytest"""
import copy
from io import BytesIO
from pathlib import Path

import pypdfium2
import pytest
from streamlit.testing.v1 import AppTest

from config.settings import CHANGE_CLASS_IDS, CLASSES
from make_test_data import make_test_data
from modules.integration import pipeline, placeholders
from modules.reporting import report_generator as report

APP = str(Path(__file__).resolve().parent.parent / "app.py")
VALIDATION = {
    "overall_accuracy": 0.913, "labels": [0, 1, 2, 3, 4, 5], "sample_count": 240,
    "confusion_matrix": [[40 if r == c else 0 for c in range(6)] for r in range(6)],
    "per_class": {c: {"precision": 0.876, "recall": 0.9, "f1": None, "support": 40} for c in range(6)},
}


@pytest.fixture(autouse=True)
def only_placeholders(monkeypatch):
    monkeypatch.setattr(pipeline, "load_function", lambda name: (getattr(placeholders, name), True))


@pytest.fixture
def practice(tmp_path):
    data = make_test_data()
    result = pipeline.run_pipeline(data / "before_aligned.tif", data / "after_aligned.tif", run_dir=tmp_path)
    context = {"area_name": "Practice area", "source": "Synthetic test pattern",
               "before_label": "Practice image 1", "after_label": "Practice image 2",
               "years": None, "metadata": {}, "is_practice": True}
    return result, context


@pytest.fixture
def real_like(practice):
    """The same files, but presented as if every real module had produced them."""
    result, context = copy.deepcopy(practice)
    result["placeholders"] = []
    context.update(area_name="My <Town> & Lake", source="Sentinel-2", years=5.0, is_practice=False,
                   before_label="01 Jan 2019 to 28 Feb 2019", after_label="01 Jan 2024 to 28 Feb 2024")
    return result, context


def read_pages(pdf: bytes) -> list[str]:
    document = pypdfium2.PdfDocument(BytesIO(pdf))
    return [" ".join(page.get_textpage().get_text_range().split()) for page in document]


def test_practice_report_has_four_pages_all_marked(practice):
    pages = read_pages(report.create_report(*practice))
    assert len(pages) == 4
    assert all(page.count(report.TEST_TEXT) == 2 for page in pages)  # header and watermark
    assert "Not validated" in pages[3]


def test_placeholder_alone_also_marks_every_page(real_like):
    result, context = real_like
    result["placeholders"] = ["detect_changes"]
    assert all(report.TEST_TEXT in page for page in read_pages(report.create_report(result, context)))


def test_real_report_is_not_marked_and_has_source_dates_and_crs(real_like):
    pages = read_pages(report.create_report(*real_like))
    assert not any("TEST REPORT" in page for page in pages)
    for expected in ("My <Town> & Lake", "Sentinel-2", "01 Jan 2019 to 28 Feb 2019",
                     "01 Jan 2024 to 28 Feb 2024", "EPSG:32645", "TerraScope"):
        assert expected in pages[0]


def test_failed_analysis_never_gives_a_report(practice):
    result, context = practice
    result["analysis"] = None
    with pytest.raises(ValueError, match="misleading"):
        report.create_report(result, context)


def test_skipped_category_is_not_shown_as_zero(real_like):
    result, context = real_like
    result["changes"]["skipped_categories"] = [3]
    result["analysis"]["area_ha"][3] = 0.0
    pages = read_pages(report.create_report(result, context))
    assert "Different crop stage Not analysed" in pages[2]
    assert "0.0 ha" not in pages[2].replace("70.0 ha", "")


def test_accuracy_is_reported_when_it_exists(real_like):
    result, context = real_like
    result["analysis"]["validation"] = VALIDATION
    details = {"dataset": "COPERNICUS/S2_SR_HARMONIZED", "scene_count": 9,
               "max_cloud_percent": 40, "valid_percent": 97.2}
    context["metadata"] = {"Earlier": details, "Later": details}
    pages = read_pages(report.create_report(result, context))
    assert len(pages) == 4
    assert "91.3%" in pages[0] and "91.3%" in pages[3]
    assert "0.88 0.90 None 40" in pages[3]


def test_no_change_and_equal_changes_are_worded_correctly(practice):
    result, _ = practice
    assert "equally large" in " ".join(report.summary_sentences(result))
    result["analysis"]["area_ha"] = dict.fromkeys(result["analysis"]["area_ha"], 0.0)
    result["analysis"]["total_changed_ha"] = 0.0
    assert "No change was detected" in report.summary_sentences(result)[0]


def run_app():
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.switch_page("modules/visualization/pages/workspace.py").run()
    next(radio for radio in app.radio if radio.label == "Images").set_value("Practice data").run()
    return next(button for button in app.button if button.label == "Run analysis").click().run()


def test_every_number_on_the_dashboard_is_in_the_pdf():
    app = run_app()
    assert not app.exception
    saved = app.session_state["analysis"]
    pages = read_pages(report.create_report(saved["result"], saved["selection"]["context"]))
    metrics = list(app.metric)               # the Summary tab
    app.session_state["result_tabs"] = "Statistics"
    metrics += list(app.run().metric)        # then the Statistics tab
    assert len(metrics) >= 6
    for metric in metrics:
        assert f"{metric.label} {metric.value}" in " ".join(pages[2:]), metric.label
    for row in app.dataframe[0].value.itertuples(index=False):
        assert f"{row[0]} {row[1]:,.1f} ha {row[2]:.2f}% {row[3]}" in pages[2]
    assert len(app.dataframe[0].value) == len(CHANGE_CLASS_IDS) and CLASSES[1] in pages[2]


def test_dashboard_offers_no_report_when_analysis_failed(monkeypatch):
    def broken(*args):
        raise ValueError("test error")
    monkeypatch.setattr(placeholders, "analyze_changes", broken)
    app = run_app()
    assert not app.exception
    assert any("No PDF report" in warning.value for warning in app.warning)
    assert "Download report (PDF)" not in [button.label for button in app.get("download_button")]
