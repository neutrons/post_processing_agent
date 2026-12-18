Post Processing Agent
=====================

New version of the post-processing agent for automated reduction and cataloging.

For the old version of the post-processing agent, see https://github.com/mantidproject/autoreduce


[![codecov](https://codecov.io/github/neutrons/post_processing_agent/graph/badge.svg?token=OYoTSnbmEL)](https://codecov.io/github/neutrons/post_processing_agent)

Configuration
-------------
A configuration must be placed in `/etc/autoreduce/post_processing.conf`.

The `configuration/post_process_consumer.conf.development` file will make a good starting
point for configuration. Here are the entries to pay attention to:

    {
        "brokers": [("localhost", 61613)],
        "amq_user": "",
        "amq_pwd": "",
        "sw_dir": "/opt/postprocessing",
        "python_dir": "/opt/postprocessing/postprocessing",
        "start_script": "python",
        "task_script": "PostProcessAdmin.py",
        "task_script_queue_arg": "-q",
        "task_script_data_arg": "-d",
        "log_file": "/opt/postprocessing/log/postprocessing.log",

        "communication_only": 1,
        "jobs_per_instrument": 2
    }

#### ActiveMQ settings

   - The ActiveMQ server settings must be set by replacing `localhost` above
     by the proper address and the `"amq_user"` and `"amq_pwd"` must be filled out.

   - If `"jobs_per_instrument"` is set to an integer greater than zero, no more than
      that number of jobs will run on a given node for a given instrument.
      Set `"jobs_per_instrument"` to zero to turn this feature off.

      If this feature is used, you must add the following to activemq.xml:

            <broker xmlns="http://activemq.apache.org/schema/core" brokerName="localhost" ... schedulerSupport="true">

            ...

            <plugins>
              <redeliveryPlugin fallbackToDeadLetter="true" sendToDlqIfMaxRetriesExceeded="true">
                <redeliveryPolicyMap>
                  <redeliveryPolicyMap>
                    <defaultEntry>
                      <redeliveryPolicy maximumRedeliveries="4" initialRedeliveryDelay="5000" redeliveryDelay="10000" />
                    </defaultEntry>
                  </redeliveryPolicyMap>
                </redeliveryPolicyMap>
              </redeliveryPlugin>
            </plugins>

#### Task time and memory limits

Post-Processing Agent will terminate a post-processing task that exceeds either the time limit or
memory usage limit. The limits and the time interval between checks are configurable in the
configuration file. The same time interval between checks applies to both the time limit and memory
usage limit.

    {
        "system_mem_limit_perc": 70.0,
        "mem_check_interval_sec": 0.2,
        "task_time_limit_minutes": 60.0
    }

#### Installation settings


#### Mantid settings

   - Don't forget to set your Mantid user's properties to send output logs to stdout:

    logging.channels.consoleChannel.class=StdoutChannel

#### Runtime settings

#### ONCat processing

The post processing agent handles cataloging raw and reduced data files in ONCat https://oncat.ornl.gov/ by
calling scripts hosted on the analysis cluster.

##### Image File Cataloging

For instruments that produce image files (e.g., FITS or TIFF format), the agent can automatically discover
and catalog these files along with the main data file. The metadata path where image file locations are
stored can be configured:

    "image_filepath_metadata_paths": ["metadata.entry.daslogs.bl10:exp:im:imagefilepath.value"]

If not specified, this defaults to the VENUS instrument metadata path. For other instruments, configure
this parameter to match the appropriate metadata path(s) in your NeXus files. Multiple paths can be specified
as an array.

The value found at a metadata path may be either a single image file or a directory holding a whole
series of images, depending on the detector. In both cases the agent catalogs only the image files
belonging to the run being cataloged, identified by the run number token the VENUS DAQ writes into
every image file name:

    Run_<run_number>

Most detectors write it after a date, as `YYYYMMDD_Run_<run_number>_...`, but TPX3 prepends a second
date (`20250428_20260310_Run_15395_...`), so the token is matched wherever it appears in the name
rather than only at the start.

Filtering by run number matters because consecutive runs of a series share one image directory: without
it, each run re-catalogs every image written by the runs before it, which grows with the length of the
series and can back up the shared autoreducers. Image files whose names do not carry the current run
number are skipped, and the number skipped is written to the agent log.

###### Enabling and disabling image cataloging

Image cataloging can be dynamically enabled or disabled per instrument, without a code change,
configuration edit, or service restart. This mirrors the `reduce_<INSTRUMENT>.py` convention used to
toggle autoreduction: the agent catalogs image files for a run **only if** the script

    /<facility>/<instrument>/shared/autoreduce/catalog_<INSTRUMENT>.py

exists (for VENUS: `/SNS/VENUS/shared/autoreduce/catalog_VENUS.py`). The agent checks for the file's
presence only; its contents are not executed. See `configuration/catalog_VENUS.py.example` for a
ready-to-deploy placeholder.

  - **To enable** image cataloging: place the script at the path above.
  - **To disable** it (e.g. to relieve a cataloging backlog): move or rename the script, for example
    `mv catalog_VENUS.py catalog_VENUS.py.disabled`.

Disabling image cataloging affects only that image substep. Cataloging of the raw data file and its
related files continues normally.


Installation
------------

Create the configuration files and edit according to your installation.

    cd configuration
    cp post_process_consumer.conf.developement /etc/autoreduce/post_processing.conf

To run, simply call

    python [installation path]/queueProcessor.py

Development environment
-----------------------

The pixi environment for running `queueProcessor.py` and tests locally is defined in `pyproject.toml`. Create and activate the pixi environment for development.

    pixi install
    pixi shell

### Local development with plot_publisher

For developers working on both `post_processing_agent` and `plot_publisher` simultaneously, you may want to use an editable install of `plot_publisher`. This is already configured in the pyproject.toml to install from the git repository.

Running the tests
-----------------

The tests for this project are all written using [pytest](https://docs.pytest.org/en/latest>).

    pixi run test

You can also run specific test suites:

    pixi run test-unit        # Unit tests only
    pixi run test-integration # Integration tests only
    pixi run test-cov        # Tests with coverage

### Integration tests

The integration tests requires activemq and the queueprocessor to be running, they will be automatically skipped if activemq is not running. This can be achieved using the docker-compose file provided,

    docker compose -f tests/integration/docker-compose.yml up -d --build

then run

    pixi run test-integration

after which you can stop docker with

    docker compose -f tests/integration/docker-compose.yml down

Running manual tests for mantidpython.py
----------------------------------------

Manual tests can be executed as

    $ pixi run python scripts/mantidpython.py /SNS/HYP/shared/auto_reduction/reduce_HYS.py [HYS nexus file] [Output Dir]

or

    $ pixi run python scripts/mantidpython.py tests/reduce_CONDA.py [Data file]  [Output dir]

as an example for how to activate a specific conda environment for reduction.

Checking an instrument autoregister config
------------------------------------------

Two processors send the reduced files of a run to Calvera:

- ``calvera_processor.CalveraReducedProcessor`` listens on ``CALVERA.REDUCED.DATA_READY`` and sends
  messages with ``"destination": "ndip"``.
- ``autoregister_processor.AutoregisterProcessor`` listens on ``AUTOREGISTER.REDUCED.DATA_READY``
  and sends messages with ``"destination": "tiled"``.

Each reports to the ``COMPLETE`` or ``ERROR`` queue next to its input queue. Both send the files in
the output directory that match the regexes in
``/<facility>/<instrument>/shared/autoregister-config.yaml``. When the instrument has no such config,
they send the files listed in the run's reduction JSON file, ``<instrument>_<run_number>.json`` in
the output directory. When the run has neither, they report an error.

    file_patterns:
      - "^{instrument}_{run_number}_reduced\\.txt$"
      - "^ort/{instrument}_{run_number}\\.ort$"
      - "^reflectivity_{run_number}_\\d+\\.dat$"
      - pattern: "^ort/{instrument}_{run_number}_(?P<angle>\\d+)\\.ort$"
        tiled_path: "{instrument}/{ipts}/run_{run_number}/angle_\\g<angle>.ort"

The placeholders ``{facility}``, ``{instrument}``, ``{ipts}`` and ``{run_number}`` are replaced with
the values for the run, where the instrument and run number come from the raw file name. They are
all optional, but a pattern without ``{run_number}`` matches the files of every run.

Each regex must match the whole path of a file relative to the run's output directory,
``/<facility>/<instrument>/<IPTS>/shared/autoreduce/``, with ``/`` as the separator and no leading
``/``. The output directory is searched recursively, so a file in a subdirectory matches a pattern
that includes the subdirectory, such as ``^ort/{instrument}_{run_number}\.ort$`` for
``/<facility>/<instrument>/<IPTS>/shared/autoreduce/ort/<instrument>_<run_number>.ort``.

An entry is either a regex or a mapping with a ``pattern`` regex and an optional ``tiled_path``,
the path of the file in Tiled. The ``tiled_path`` can refer to the groups captured by the regex
as ``\1`` or ``\g<name>``. If a file matches more than one entry, the first one sets its
``tiled_path``. Each output file in the message to Calvera has a ``tiled_path`` key when its entry
configures one, and two files with the same ``tiled_path`` are an error.

The message to Calvera gives the facility, instrument and IPTS in uppercase, as in the locations of
its output files, e.g. ``REF_L`` for a request for ``ref_l``.

To list the files that would be registered for a run, with their Tiled paths, execute

    $ pixi run python scripts/check_autoregister_config.py [nexus file] [Output Dir]

The script matches the patterns against the paths relative to ``[Output Dir]``, which is the run's
``/<facility>/<instrument>/<IPTS>/shared/autoreduce`` directory or a copy of it.

To check a config in another location before adding it to the instrument's ``shared`` directory, pass
its path with ``--config``:

    $ pixi run python scripts/check_autoregister_config.py --config [config file] [nexus file] [Output Dir]


Running with docker
-------------------

```shell
docker build --tag postprocessing .
docker run --network host postprocessing
```

Creating a new release
----------------------
1. Update the version number in [SPECS/postprocessing.spec](SPECS/postprocessing.spec) and
   [pyproject.toml](pyproject.toml) and commit the change to `main`.
2. Create a new tag and create a release from the tag (see the three dots menu
   for the tag at https://github.com/neutrons/post_processing_agent/tags).
3. Build the RPM using `make build/rpm` and upload the `.rpm` and `.srpm` files as release
   assets to the GitHub release page.
