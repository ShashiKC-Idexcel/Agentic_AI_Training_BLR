"""Write an empty `pywin32` wheel so the Linux ARM64 build works when pip runs on Windows.

Newer `mcp` releases depend on `pywin32; sys_platform == "win32"`. pip evaluates that marker for the
machine it runs on (Windows), not the --platform it builds for (Linux), and no Linux pywin32 wheel exists,
so the agent package fails with "No matching distribution found for pywin32". This placeholder satisfies
the requirement; it contains no code and is never imported on the Linux runtime.

    python setup/make_pywin32_stub.py <out_dir>     # build_and_deploy.sh calls this on Windows only
"""

import base64
import hashlib
import sys
import zipfile
from pathlib import Path

NAME, VERSION = "pywin32", "311"


def main(out_dir: str) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    wheel = out / f"{NAME}-{VERSION}-py3-none-any.whl"
    dist = f"{NAME}-{VERSION}.dist-info"
    files = {
        f"{dist}/METADATA": f"Metadata-Version: 2.1\nName: {NAME}\nVersion: {VERSION}\n"
                            "Summary: empty placeholder for Linux builds from Windows\n",
        f"{dist}/WHEEL": "Wheel-Version: 1.0\nGenerator: stub\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    record = []
    for path, text in files.items():
        data = text.encode()
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record.append(f"{path},sha256={digest},{len(data)}")
    record.append(f"{dist}/RECORD,,")
    files[f"{dist}/RECORD"] = "\n".join(record) + "\n"
    with zipfile.ZipFile(wheel, "w") as z:
        for path, text in files.items():
            z.writestr(path, text)
    return wheel


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else ".build/stubwheels"))
