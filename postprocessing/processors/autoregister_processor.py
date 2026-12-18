"""
Processor that sends the reduced files of a run to Calvera with the destination "tiled"

@copyright: 2026 Oak Ridge National Laboratory
"""

from .calvera_processor import CalveraReducedProcessor


class AutoregisterProcessor(CalveraReducedProcessor):
    """
    Send the reduced files of a run to Calvera with the destination "tiled", as listed by the
    instrument's autoregister config or, without one, by the run's reduction JSON file
    """

    ## Input queue
    _message_queue = "/queue/AUTOREGISTER.REDUCED.DATA_READY"
    COMPLETE_QUEUE = "/queue/AUTOREGISTER.REDUCED.COMPLETE"
    ERROR_QUEUE = "/queue/AUTOREGISTER.REDUCED.ERROR"
    DESTINATION = "tiled"
