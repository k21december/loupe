"""Datasheet lookup returns the right page number from a real PDF."""
import shutil
import subprocess

import pytest

from friday.bench import Bench


@pytest.mark.skipif(not (shutil.which("soffice") and shutil.which("pdftotext")), reason="tools missing")
def test_finds_the_page(tmp_path):
    src = tmp_path / "sheet.txt"
    src.write_text("LM0000 regulator\n" + "\f" + "Electrical characteristics\nDropout voltage 1.1 V typical\n")
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{tmp_path}/lo", "--convert-to", "pdf",
                    "--outdir", str(tmp_path), str(src)], check=True, capture_output=True, timeout=120)
    out = Bench(tmp_path / "home").datasheet_search(str(tmp_path / "sheet.pdf"), "dropout voltage")
    assert out["matches"][0]["pdf_page"] == 2
    assert "Dropout voltage 1.1 V typical" in out["matches"][0]["lines"]
