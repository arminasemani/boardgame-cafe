import sys
import os
from importlib.util import spec_from_file_location

class NinePPathFinder:
    """
    Ensures newly created Python modules are discoverable even when the host
    filesystem uses 9p VFS directory listing caching.
    """
    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        if path:
            for p in path:
                mod_name = fullname.split(".")[-1]
                candidate = os.path.join(p, mod_name + ".py")
                if os.path.isfile(candidate):
                    return spec_from_file_location(fullname, candidate)
                pkg_candidate = os.path.join(p, mod_name, "__init__.py")
                if os.path.isfile(pkg_candidate):
                    return spec_from_file_location(fullname, pkg_candidate, submodule_search_locations=[os.path.join(p, mod_name)])
        return None

if not any(getattr(h, "__name__", "") == "NinePPathFinder" for h in sys.meta_path):
    sys.meta_path.insert(0, NinePPathFinder)
