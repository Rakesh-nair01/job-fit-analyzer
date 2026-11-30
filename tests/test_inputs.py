import pytest

from job_fit.inputs import read_upload


def test_reads_text_file():
    assert read_upload("cv.txt", "Product Manager\nSQL".encode()) == "Product Manager\nSQL"


def test_rejects_unknown_types():
    with pytest.raises(ValueError):
        read_upload("cv.docx", b"...")
