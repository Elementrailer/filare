"""Filare developer/maintenance tools (CLI helpers).

Marked as a regular package so it is included in the built distribution.
With ``[tool.setuptools.packages.find] namespaces = false`` a missing
``__init__.py`` here meant ``filare.tools`` was silently dropped from the
wheel/sdist, breaking the ``filare-check-overlap`` entry point. Keep imports
out of this file to avoid pulling in optional deps (e.g. playwright).
"""
