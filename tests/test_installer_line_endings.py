"""Git for Windows autocrlf must preserve the bytes bound by installer receipts."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_autocrlf_checkout_preserves_canonical_plugin_and_runtime_bytes(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    files = {".gitattributes": (ROOT / ".gitattributes").read_bytes()}
    for prefix in ("skills/setup/scripts", "plugins/dreaming-lens/skills/setup/scripts"):
        for name in ("setup.py", "setup.sh", "setup.ps1", "windows-security.ps1"):
            files[prefix + "/" + name] = (ROOT / "skills/setup/scripts" / name).read_bytes()
    for prefix in ("plugins/dreaming-lens/runtime", "runtime"):
        files[prefix + "/requirements.txt"] = b"fixture==1 \\\n    --hash=sha256:fixture\n"
        files[prefix + "/manifest.json"] = b'{"fixture":true}\n'
        files[prefix + "/openai_tools_images-0.2.2-py3-none-any.whl"] = b"binary\x00\r\n\n"
    for name, data in files.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(cwd, *args):
        subprocess.run(
            ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(cwd), *args],
            env=env,
            capture_output=True,
            check=True,
            timeout=15,
        )

    git(source, "init", "--quiet", "--template=")
    git(source, "add", ".")
    git(
        source,
        "-c",
        "user.name=Offline fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "-m",
        "offline fixture",
    )
    checkout = tmp_path / "autocrlf checkout"
    git(
        tmp_path,
        "-c",
        "core.autocrlf=true",
        "clone",
        "--quiet",
        "--no-local",
        str(source),
        str(checkout),
    )
    for name, data in files.items():
        if name != ".gitattributes":
            assert (checkout / name).read_bytes() == data, name
