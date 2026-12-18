"""
Processor that registers reduced files in Tiled through Calvera

The files to register are the ones in the output directory that match the instrument's
autoregister config. Instruments without that config are skipped.

@copyright: 2026 Oak Ridge National Laboratory
"""

import copy
import logging
import os
import re
from typing import NamedTuple, Optional

import yaml
from .calvera_processor import CalveraProcessor

## Per-instrument config, in /<facility>/<instrument>/shared/
AUTOREGISTER_CONFIG_FILE = "tiled-autoregister-config.yaml"

PLACEHOLDERS = ("facility", "instrument", "ipts", "run_number")


class FilePattern(NamedTuple):
    """A file pattern compiled for one run, with the template of the file's path in Tiled, if configured"""

    regex: re.Pattern
    tiled_path: Optional[str] = None


def autoregister_config_path(facility, instrument):
    """Return the path of the instrument's autoregister config"""
    return os.path.join("/", facility, instrument, "shared", AUTOREGISTER_CONFIG_FILE)


def run_placeholders(data_file, facility, ipts):
    """
    Return the placeholder values for a run.

    The instrument and run number come from the raw file name, ``<instrument>_<run_number>.nxs.h5``.
    """
    instrument, run_number = os.path.basename(data_file).removesuffix(".nxs.h5").rsplit("_", 1)
    return {"facility": facility, "instrument": instrument, "ipts": ipts, "run_number": run_number}


def load_file_patterns(config_path):
    """
    Return the entries under ``file_patterns`` in the autoregister config.

    Each entry is either a regex string or a mapping with a ``pattern`` regex and an optional
    ``tiled_path`` template. Entries are returned as ``{"pattern": ..., "tiled_path": ...}``
    dictionaries, with ``tiled_path`` set to None when it is not configured.
    """
    with open(config_path) as f:
        config = yaml.safe_load(f) or {}
    file_patterns = config.get("file_patterns") if isinstance(config, dict) else None
    if not isinstance(file_patterns, list) or not file_patterns:
        raise ValueError(f"{config_path} does not define a list of file_patterns")

    entries = []
    for file_pattern in file_patterns:
        if isinstance(file_pattern, str):
            entries.append({"pattern": file_pattern, "tiled_path": None})
        elif isinstance(file_pattern, dict) and isinstance(file_pattern.get("pattern"), str):
            tiled_path = file_pattern.get("tiled_path")
            if tiled_path is not None and not isinstance(tiled_path, str):
                raise ValueError(f"{config_path}: tiled_path of {file_pattern['pattern']!r} is not a string")
            entries.append({"pattern": file_pattern["pattern"], "tiled_path": tiled_path})
        else:
            raise ValueError(f"{config_path}: {file_pattern!r} is neither a regex nor a mapping with a pattern")
    return entries


def compile_file_patterns(file_patterns, placeholders):
    """
    Compile the file patterns from ``load_file_patterns`` for one run.

    The placeholders ``{facility}``, ``{instrument}``, ``{ipts}`` and ``{run_number}`` in a
    pattern or a Tiled path template are replaced with the values for the run.
    """
    compiled = []
    for file_pattern in file_patterns:
        pattern = file_pattern["pattern"]
        tiled_path = file_pattern["tiled_path"]
        for name in PLACEHOLDERS:
            value = str(placeholders[name])
            pattern = pattern.replace("{" + name + "}", re.escape(value))
            if tiled_path is not None:
                # Escape backslashes since the template is expanded with re.Match.expand
                tiled_path = tiled_path.replace("{" + name + "}", value.replace("\\", "\\\\"))
        compiled.append(FilePattern(re.compile(pattern), tiled_path))
    return compiled


def find_matching_files(file_patterns, output_dir):
    """
    Return the files under ``output_dir`` that match the compiled file patterns, sorted by location.

    A regex must match the whole path of the file relative to ``output_dir``, with ``/`` as the
    separator, so a pattern can include subdirectories. If a file matches more than one pattern,
    the first one sets its Tiled path, which is the pattern's template expanded with the groups
    captured by the regex. Each file is returned as ``{"location": ...}``, with a ``tiled_path``
    key when the matching pattern has a Tiled path template.
    """
    matching_files = []
    for dir_path, _, file_names in os.walk(output_dir):
        for file_name in file_names:
            file_path = os.path.join(dir_path, file_name)
            relative_path = os.path.relpath(file_path, output_dir).replace(os.sep, "/")
            for file_pattern in file_patterns:
                match = file_pattern.regex.fullmatch(relative_path)
                if match:
                    output_file = {"location": file_path}
                    if file_pattern.tiled_path is not None:
                        output_file["tiled_path"] = match.expand(file_pattern.tiled_path)
                    matching_files.append(output_file)
                    break
    matching_files.sort(key=lambda output_file: output_file["location"])

    locations_by_tiled_path = {}
    for output_file in matching_files:
        if "tiled_path" in output_file:
            locations_by_tiled_path.setdefault(output_file["tiled_path"], []).append(output_file["location"])
    duplicates = {path: locations for path, locations in locations_by_tiled_path.items() if len(locations) > 1}
    if duplicates:
        details = "; ".join(f"{path}: {', '.join(locations)}" for path, locations in duplicates.items())
        raise ValueError(f"More than one file maps to the same tiled_path: {details}")

    return matching_files


def build_reduced_data_info(data_file, output_files):
    """Return the reduced data info in the shape of a reduction JSON file"""
    return {"input_files": [data_file], "output_files": output_files}


class TiledAutoregisterProcessor(CalveraProcessor):
    """
    Send the reduced files that match the instrument's autoregister config to Calvera
    """

    ## Input queue
    _message_queue = "/queue/AUTOREGISTER.REDUCED.DATA_READY"
    COMPLETE_QUEUE = "/queue/AUTOREGISTER.REDUCED.COMPLETE"
    ERROR_QUEUE = "/queue/AUTOREGISTER.REDUCED.ERROR"

    def _autoregister_config_path(self):
        return autoregister_config_path(self.facility, self.instrument)

    def _prepare_send_data(self):
        config_path = self._autoregister_config_path()
        placeholders = run_placeholders(self.data_file, self.facility, self.proposal)
        file_patterns = compile_file_patterns(load_file_patterns(config_path), placeholders)
        output_files = find_matching_files(file_patterns, self.output_dir)
        if not output_files:
            raise Exception(f"No files in {self.output_dir} match the patterns in {config_path}")

        to_send = copy.deepcopy(self.data)
        to_send["type"] = "reduced"
        # The fields as the file locations of the message spell them, e.g. REF_L for ref_l
        to_send["facility"] = self.facility
        to_send["instrument"] = self.instrument
        to_send["ipts"] = self.proposal
        to_send["reduced_data_info"] = build_reduced_data_info(self.data_file, output_files)
        return to_send

    def __call__(self):
        """
        Execute the job, only for an instrument with an autoregister config
        """
        config_path = self._autoregister_config_path()
        if not os.path.exists(config_path):
            logging.info("Could not find %s so will not send to Calvera", config_path)
            return
        super().__call__()
