"""
`   Processor for Calvera cataloging

   @copyright: 2023 Oak Ridge National Laboratory
"""

import copy
import logging
import json
import os
import requests
from .autoregister_config import (
    autoregister_config_path,
    build_reduced_data_info,
    compile_file_patterns,
    find_matching_files,
    load_file_patterns,
    run_placeholders,
)
from .base_processor import BaseProcessor


class CalveraProcessor(BaseProcessor):
    """
    Define post-processing task
    """

    ## Input queue
    _message_queue = "/queue/CALVERA.RAW.DATA_READY"
    COMPLETE_QUEUE = "/queue/CALVERA.RAW.COMPLETE"
    ERROR_QUEUE = "/queue/CALVERA.RAW.ERROR"

    def _prepare_send_data(self):
        to_send = copy.deepcopy(self.data)
        to_send["type"] = "raw"
        return to_send

    def send_to_calvera(self):
        res = {}
        try:
            data_to_send = self._prepare_send_data()
            response = requests.post(self.configuration.calvera_ingest_url, json=data_to_send, timeout=3)
            if response.status_code == 200:
                success = True
            else:
                success = False
                res["error"] = f"SENDING TO Calvera: {response.text}"
        except Exception as e:
            success = False
            res["error"] = f"SENDING TO Calvera: {e}"

        return success, res

    def __call__(self):
        """
        Execute the job
        """
        success, status_data = self.send_to_calvera()
        self.data.update(status_data)
        if success:
            self.send(self.COMPLETE_QUEUE, json.dumps(self.data))
        else:
            self.send(self.ERROR_QUEUE, json.dumps(self.data))


class CalveraReducedProcessor(CalveraProcessor):
    """
    Defines post-processing task for reduced data

    The reduced files are the ones listed by the instrument's autoregister config, which takes
    precedence over the run's reduction JSON file.
    """

    ## Input queue
    _message_queue = "/queue/CALVERA.REDUCED.DATA_READY"
    COMPLETE_QUEUE = "/queue/CALVERA.REDUCED.COMPLETE"
    ERROR_QUEUE = "/queue/CALVERA.REDUCED.ERROR"
    ## Service that Calvera sends the reduced files to
    DESTINATION = "ndip"

    def _read_reduced_data(self, filepath):
        if not os.path.exists(filepath):
            logging.info("Could not find %s so will not send to Calvera", filepath)
            return None

        with open(filepath) as f:
            contents = json.load(f)
            if "input_files" not in contents or "output_files" not in contents:
                logging.info(
                    "%s does not appear to be a JSON reduction file so will not send to Calvera",
                    filepath,
                )
                return None

        return contents

    def _autoregister_config_path(self):
        return autoregister_config_path(self.facility, self.instrument)

    def _build_reduced_data_info(self, config_path):
        """Build the reduced data info from the files in the output directory that match the autoregister config"""
        placeholders = run_placeholders(self.data_file, self.facility, self.proposal)
        file_patterns = compile_file_patterns(load_file_patterns(config_path), placeholders)
        output_files = find_matching_files(file_patterns, self.output_dir)
        if not output_files:
            raise Exception(f"No files in {self.output_dir} match the patterns in {config_path}")
        return build_reduced_data_info(self.data_file, output_files)

    def _prepare_send_data(self):
        to_send = copy.deepcopy(self.data)
        to_send["type"] = "reduced"
        to_send["destination"] = self.DESTINATION
        # The fields as the file locations of the message spell them, e.g. REF_L for ref_l
        to_send["facility"] = self.facility
        to_send["instrument"] = self.instrument
        to_send["ipts"] = self.proposal
        config_path = self._autoregister_config_path()
        if os.path.exists(config_path):
            reduced_data_info = self._build_reduced_data_info(config_path)
        else:
            raw_file_name = os.path.basename(self.data["data_file"])
            reduction_file_name = raw_file_name.replace(".nxs.h5", ".json")
            reduction_file_path = os.path.join(self.output_dir, reduction_file_name)
            reduced_data_info = self._read_reduced_data(reduction_file_path)
        if not reduced_data_info:
            raise Exception("Cannot read reduced data info")
        to_send["reduced_data_info"] = reduced_data_info
        return to_send
