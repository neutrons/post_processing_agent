import json

import pytest

from postprocessing.processors.calvera_processor import CalveraReducedProcessor


@pytest.fixture
def processor(tmp_path):
    """A reduced processor whose raw file and output directory live under tmp_path"""
    raw_file = tmp_path / "nexus" / "REF_L_12345.nxs.h5"
    raw_file.parent.mkdir()
    raw_file.touch()
    data = {
        "data_file": str(raw_file),
        "facility": "SNS",
        "instrument": "REF_L",
        "ipts": "IPTS-1",
        "run_number": "12345",
    }
    proc = CalveraReducedProcessor(data, conf=None, send_function=None)
    proc.output_dir = str(tmp_path / "autoreduce")
    (tmp_path / "autoreduce").mkdir()
    return proc


def test_fields_in_uppercase(tmp_path):
    raw_file = tmp_path / "REF_L_12345.nxs.h5"
    raw_file.touch()
    data = {
        "data_file": str(raw_file),
        "facility": "sns",
        "instrument": "ref_l",
        "ipts": "ipts-1",
        "run_number": "12345",
    }
    proc = CalveraReducedProcessor(data, conf=None, send_function=None)
    reduction_info = {"input_files": ["a"], "output_files": [{"location": "b"}]}
    proc.output_dir = str(tmp_path)
    with open(tmp_path / "REF_L_12345.json", "w") as f:
        json.dump(reduction_info, f)

    to_send = proc._prepare_send_data()

    assert (to_send["facility"], to_send["instrument"], to_send["ipts"]) == ("SNS", "REF_L", "IPTS-1")
    assert proc.data["instrument"] == "ref_l"


def write_reduction_json(processor):
    reduction_info = {"input_files": ["a"], "output_files": [{"location": "b"}]}
    with open(f"{processor.output_dir}/REF_L_12345.json", "w") as f:
        json.dump(reduction_info, f)
    return reduction_info


def test_reduction_json(processor):
    reduction_info = write_reduction_json(processor)

    to_send = processor._prepare_send_data()

    assert to_send["type"] == "reduced"
    assert to_send["reduced_data_info"] == reduction_info


def test_no_reduction_json(processor):
    with pytest.raises(Exception, match="Cannot read reduced data info"):
        processor._prepare_send_data()
