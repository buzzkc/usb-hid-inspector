# Third-party notices

USB HID Inspector bundles **unmodified** wheel files of the following packages in
`wheels/` so it can be installed without internet access. They are installed into
a private virtual environment and imported as ordinary Python libraries. Each
package remains under its own license, reproduced in full in the `licenses/`
folder (and inside each `.whl` file's `.dist-info` directory).

| Package | Version | License | Project |
|---|---|---|---|
| rich | 15.0.0 | MIT | https://github.com/Textualize/rich |
| pyudev | 0.24.4 | LGPL-2.1-or-later | https://github.com/pyudev/pyudev |
| Pygments | 2.21.0 | BSD-2-Clause | https://pygments.org |
| markdown-it-py | 3.0.0 | MIT | https://github.com/executablebooks/markdown-it-py |
| mdurl | 0.1.2 | MIT | https://github.com/executablebooks/mdurl |

**pyudev (LGPL-2.1-or-later):** the bundled copy is the unmodified upstream
release. Its complete source code is available from the project page above and
from PyPI (https://pypi.org/project/pyudev/). You may replace it with any other
compatible version: delete or replace the wheel in `wheels/`, or install a
different version into `venv/` with `venv/bin/pip install pyudev==<version>`.

The decoding tables in `usb_hid_inspector/hid_usages.py` are names taken from the
publicly available *USB HID Usage Tables* specification published by the USB
Implementers Forum. USB HID Inspector is not affiliated with or endorsed by the
USB-IF.
