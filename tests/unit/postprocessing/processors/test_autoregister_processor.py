import json
from types import SimpleNamespace

import pytest

from postprocessing.processors.autoregister_processor import AutoregisterProcessor


@pytest.fixture
def processor(tmp_path, monkeypatch):
    """An autoregister processor whose raw file, output directory and instrument config live under tmp_path"""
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
    proc = AutoregisterProcessor(data, conf=SimpleNamespace(calvera_ingest_url="http://calvera"), send_function=None)
    proc.output_dir = str(tmp_path / "autoreduce")
    (tmp_path / "autoreduce").mkdir()
    monkeypatch.setattr(proc, "_autoregister_config_path", lambda: str(tmp_path / "config.yaml"))
    return proc


@pytest.fixture
def sent(processor, monkeypatch):
    """The AMQ messages and Calvera requests the processor sends"""
    sent = {"amq": [], "calvera": []}
    processor._send_function = lambda destination, message: sent["amq"].append((destination, json.loads(message)))

    def post(url, json, timeout):
        sent["calvera"].append((url, json))
        return SimpleNamespace(status_code=200, text="")

    monkeypatch.setattr("postprocessing.processors.calvera_processor.requests.post", post)
    return sent


def test_input_queue():
    assert AutoregisterProcessor.get_input_queue_name() == "/queue/AUTOREGISTER.REDUCED.DATA_READY"


def test_call_with_config(processor, sent):
    with open(processor._autoregister_config_path(), "w") as f:
        f.write('file_patterns:\n  - "^{instrument}_{run_number}_reduced\\\\.txt$"\n')
    open(f"{processor.output_dir}/REF_L_12345_reduced.txt", "w").close()

    processor()

    [(url, to_send)] = sent["calvera"]
    assert url == "http://calvera"
    assert to_send["type"] == "reduced"
    assert to_send["destination"] == "tiled"
    assert to_send["reduced_data_info"] == {
        "input_files": [processor.data_file],
        "output_files": [{"location": f"{processor.output_dir}/REF_L_12345_reduced.txt"}],
    }
    assert [destination for destination, _ in sent["amq"]] == ["/queue/AUTOREGISTER.REDUCED.COMPLETE"]


def test_call_with_reduction_json(processor, sent):
    reduction_info = {"input_files": ["a"], "output_files": [{"location": "b"}]}
    with open(f"{processor.output_dir}/REF_L_12345.json", "w") as f:
        json.dump(reduction_info, f)

    processor()

    [(_, to_send)] = sent["calvera"]
    assert to_send["destination"] == "tiled"
    assert to_send["reduced_data_info"] == reduction_info
    assert [destination for destination, _ in sent["amq"]] == ["/queue/AUTOREGISTER.REDUCED.COMPLETE"]


def test_call_without_config_or_reduction_json(processor, sent):
    processor()

    assert sent["calvera"] == []
    [(destination, message)] = sent["amq"]
    assert destination == "/queue/AUTOREGISTER.REDUCED.ERROR"
    assert message["error"] == "SENDING TO Calvera: Cannot read reduced data info"
