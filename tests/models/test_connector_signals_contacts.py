from filare.flows.build_harness import _build_metadata, build_harness_from_yaml_data
from filare.models.connector import ConnectorModel


def test_connector_model_carries_signals_and_contacts():
    model = ConnectorModel(
        designator="X1",
        pinlabels=["GND", "5V"],
        signals=["GND", "P5V"],
        contacts="CR-S",
    )
    connector = model.to_connector()
    assert connector.signals == ["GND", "P5V"]
    assert connector.contacts == "CR-S"


def test_connector_model_defaults_are_none():
    connector = ConnectorModel(designator="X1", pincount=2).to_connector()
    assert connector.signals is None
    assert connector.contacts is None


def _extra_metadata(tmp_path):
    """Build extra metadata required by Metadata dataclass."""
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


def test_yaml_template_path_accepts_signals_and_contacts(tmp_path):
    yaml_data = {
        "connectors": {
            "X1": {
                "pinlabels": ["GND", "5V"],
                "signals": {"1": "GND", "2": "P5V"},
                "contacts": {"1": "CR-A", "2": "CR-B"},
            },
            "X2": {"pincount": 2},
        },
        "cables": {"W1": {"wirecount": 2}},
        "connections": [[{"X1": [1, 2]}, {"W1": [1, 2]}, {"X2": [1, 2]}]],
    }
    metadata = _build_metadata(
        tmp_path / "h.yml", yaml_data, _extra_metadata(tmp_path), "h"
    )
    harness = build_harness_from_yaml_data(yaml_data, metadata, "h")
    assert harness.connectors["X1"].signals == {"1": "GND", "2": "P5V"}
    assert harness.connectors["X1"].contacts == {"1": "CR-A", "2": "CR-B"}
    assert harness.connectors["X2"].signals is None
