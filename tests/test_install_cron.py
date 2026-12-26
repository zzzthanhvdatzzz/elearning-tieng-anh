import os
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None, reason="Cron installer requires a POSIX host and Bash")
def test_cron_install_and_remove_leave_other_jobs_alone(tmp_path, monkeypatch):
    project = tmp_path / "English Hub"
    scripts = project / "scripts"
    scripts.mkdir(parents=True)
    source = Path(__file__).resolve().parents[1] / "scripts" / "install_cron.sh"
    script = scripts / source.name
    shutil.copy(source, script)

    fake_crontab = tmp_path / "crontab"
    fake_crontab.write_text(
        '#!/bin/sh\n'
        'if [ "$1" = -l ]; then cat "$TEST_CRON_SPOOL"; '
        'else cat > "$TEST_CRON_SPOOL.new" && mv "$TEST_CRON_SPOOL.new" "$TEST_CRON_SPOOL"; fi\n',
    )
    fake_crontab.chmod(0o755)
    spool = tmp_path / "spool"
    unrelated = "15 12 * * * /usr/bin/true"
    old = f"0 7 * * 1 cd {project} && /usr/bin/python3 -m app.jobs.weekly_email >> {project}/data/logs/weekly-email.log 2>&1"
    spool.write_text(f"{unrelated}\n# elearning-nhom05 weekly-email\n{old}\n{old}\n")
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setenv("TEST_CRON_SPOOL", str(spool))

    command = ["bash", str(script)]
    subprocess.run(command, check=True, capture_output=True)
    installed = spool.read_text().splitlines()
    assert installed[0] == unrelated and len(installed) == 4 and old not in installed
    subprocess.run(command, check=True, capture_output=True)
    assert spool.read_text().splitlines() == installed
    subprocess.run(command + ["--remove"], check=True, capture_output=True)
    assert spool.read_text().splitlines() == [unrelated]
