"""Small self-contained parts the app uses.

Each part is one module in this package, loaded with `use_part`, which lets
the app replace one part with its own version.
"""
import importlib
import importlib.util
from types import ModuleType

OVERRIDES = "overrides"  # app subpackage holding its own versions of parts


def use_part(part: str, project_package: str) -> ModuleType:
    """Return the app's own version of `part` if it has one, else this package's.

    The app's version lives at `<project_package>/overrides/<part>.py`;
    deleting that file reverts the app to this package's part.
    """
    override = f"{project_package}.{OVERRIDES}.{part}"
    try:
        has_override = importlib.util.find_spec(override) is not None
    except ModuleNotFoundError as err:
        # Only "there is no overrides folder" means "use this package";
        # any other missing module is a real error and must surface.
        if err.name != f"{project_package}.{OVERRIDES}":
            raise
        has_override = False
    return importlib.import_module(override if has_override else f"{__name__}.{part}")
