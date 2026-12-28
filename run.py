"""Launch DOWNFORCE from the source distribution."""

import os
from multiprocessing import freeze_support

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

if __name__ == "__main__":
    freeze_support()
    from downforce.app import main

    main()
