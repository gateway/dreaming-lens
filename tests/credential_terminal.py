"""Drive hidden input through a real PTY without placing a sentinel in argv or output."""

import os
import pty
import select
import subprocess
import termios
import time


def hidden_setup(executable, environment, key, *, cwd):
    master, slave = pty.openpty()
    process = subprocess.Popen(
        [str(executable), "keys", "set"],
        env=environment,
        cwd=cwd,
        stdin=slave,
        stdout=slave,
        stderr=slave,
        start_new_session=True,
    )
    transcript = b""
    sent = False
    deadline = time.monotonic() + 15
    try:
        while time.monotonic() < deadline:
            readable, _, _ = select.select([master], [], [], 0.05)
            if readable:
                transcript += os.read(master, 65536)
            if b"OpenAI API key (hidden;" in transcript and not sent:
                if termios.tcgetattr(slave)[3] & termios.ECHO:
                    raise AssertionError("Terminal echo must be disabled before key input")
                os.write(master, key.encode() + b"\n")
                sent = True
            if process.poll() is not None:
                while select.select([master], [], [], 0)[0]:
                    chunk = os.read(master, 65536)
                    if not chunk:
                        break
                    transcript += chunk
                if key.encode() in transcript:
                    raise AssertionError("Credential leaked into terminal output")
                return process.returncode, transcript.decode()
        raise AssertionError("Hidden-input command did not finish")
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        os.close(master)
        os.close(slave)
