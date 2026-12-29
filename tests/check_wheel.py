# Copyright 2026 Softwell S.r.l.
# Licensed under the Apache License, Version 2.0.

"""Verify the exact wheel payload against the reviewed checkout."""

import sys
import tomllib
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile


def main():
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    package = project["name"].replace("-", "_")
    info = f"{package}-{project['version']}.dist-info"
    files = {
        f"{package}/{item}": Path("src", package, item)
        for item in ("__init__.py", "pages/index.py", "pages/index_aux.js", "pages/kajenn-mark.png")
    }
    for notice in ("LICENSE", "NOTICE"):
        files[f"{info}/licenses/{notice}"] = Path(notice)
    expected = set(files) | {f"{info}/{name}" for name in ("METADATA", "WHEEL", "RECORD")}
    with ZipFile(sys.argv[1]) as wheel:
        assert sorted(wheel.namelist()) == sorted(expected)
        for name, path in files.items():
            assert wheel.read(name) == path.read_bytes(), name
        meta = BytesParser().parsebytes(wheel.read(f"{info}/METADATA"))
        assert meta["Name"] == project["name"]
        assert meta["Version"] == project["version"]
        assert meta["License-Expression"] == "Apache-2.0"
        assert not meta["Author-email"] and not meta["Maintainer-email"]
        assert meta.get_payload().strip() == Path("README.md").read_text().strip()


if __name__ == "__main__":
    main()
