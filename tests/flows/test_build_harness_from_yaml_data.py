from filare.flows.build_harness import _build_metadata, build_harness_from_yaml_data


def _yaml_data():
    return {
        "connectors": {"J1": {"pincount": 2}, "J2": {"pincount": 2}},
        "cables": {"W1": {"wirecount": 2}},
        "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
    }


def _extra_metadata(tmp_path):
    # Metadata has several required fields (see filare.models.metadata.Metadata)
    # with no defaults; mirrors the `extra_metadata` fixture in
    # tests/flows/test_build_harness.py so _build_metadata can construct a
    # valid Metadata instance.
    return {
        "output_dir": tmp_path,
        "output_names": [],
        "titlepage": tmp_path / "titlepage",
        "sheet_total": 1,
        "sheet_current": 1,
        "sheet_name": "S",
        "files": [],
        "use_qty_multipliers": False,
        "multiplier_file_name": "qty.txt",
    }


def test_builds_harness_without_touching_filesystem(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    yaml_data = _yaml_data()
    metadata = _build_metadata(
        tmp_path / "h.yml", yaml_data, _extra_metadata(tmp_path), "h"
    )

    harness = build_harness_from_yaml_data(yaml_data, metadata, "h")

    assert set(harness.connectors) == {"J1", "J2"}
    assert set(harness.cables) == {"W1"}
    assert len(harness.cables["W1"]._connections) == 2
    assert harness.bom  # populate_bom() ran
    # pure build: no .document.yaml / document_hashes.yaml side effects
    assert list(tmp_path.iterdir()) == []
