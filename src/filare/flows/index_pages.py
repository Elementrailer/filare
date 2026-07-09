"""Flow helpers for titlepage and index page generation."""

import contextlib
import sys
from pathlib import Path
from typing import Dict, Iterable

from filare.errors import FilareRenderException
from filare.parser import parse_metadata_files
from filare.render.html import generate_titlepage

try:  # WeasyPrint needs system libs (pango/gobject); keep PDF optional.
    # WeasyPrint prints an import-failure banner to stdout; redirect it to
    # stderr so it cannot corrupt machine-readable stdout (e.g. graph export).
    with contextlib.redirect_stdout(sys.stderr):
        from filare.render.pdf import generate_pdf_output
except (ImportError, OSError):  # pragma: no cover

    def generate_pdf_output(*args, **kwargs) -> None:
        raise FilareRenderException(
            "PDF output requires WeasyPrint and its system libraries"
        )


def build_titlepage(
    metadata_files: Iterable[Path],
    extra_metadata: Dict,
    shared_bom: Dict,
    for_pdf: bool = False,
):
    """Generate a titlepage (and optionally PDF variant) from metadata and shared BOM."""
    yaml_data = parse_metadata_files(tuple(metadata_files))
    generate_titlepage(yaml_data, extra_metadata, shared_bom, for_pdf=for_pdf)


def build_pdf_bundle(html_paths):
    """Generate a consolidated PDF from a list of HTML paths."""
    generate_pdf_output(html_paths)
