"""Which rules rerun, and when, as reported by buck2 itself."""

import os
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from project import Project, copy_project

POC = Path(__file__).parent

NOW = "root//:now.txt"
HOURLY = "root//:hourly.txt"

RELEASE_STAT = "root//upstream:release.stat"
RELEASE = "root//upstream:release"
VERSION = "root//upstream:version.txt"
BANNER = "root//upstream:banner.txt"

PROBE = "root//probe:probe"
STAMP = "root//probe:stamp"
STAMP_STAT = "root//probe:stamp.stat"


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Project]:
    with copy_project(POC, tmp_path) as project:
        yield project


def probe(cmd: str, srcs: str = "[]"):
    """A build file defining PROBE, a rule that runs from the project root."""
    return f"""
load("//:external.bzl", "external_file", "external_stamp")
genrule(name="probe", out="o", srcs={srcs}, cmd="{cmd}", repo_relative_root=True)
"""


class DescribeHourly:
    def it_reruns_dependents_only_when_the_hour_changes(self, project: Project):
        project.write_package("probe", probe("cat $(location //:hourly.txt) > $OUT"))
        assert project.build(PROBE, now="2030-01-01T05:00") == {NOW, HOURLY, PROBE}
        assert project.build(PROBE, now="2030-01-01T05:59") == {NOW, HOURLY}
        assert project.build(PROBE, now="2030-01-01T06:00") == {NOW, HOURLY, PROBE}

    def it_is_the_time_truncated_to_the_hour(self, project: Project):
        assert project.output(HOURLY, now="2030-01-01T05:59") == "2030-01-01T05\n"


class DescribeNow:
    def it_reruns_every_build(self, project: Project):
        assert project.build(NOW) == {NOW}
        assert project.build(NOW) == {NOW}

    def it_does_not_rerun_while_pinned(self, project: Project):
        assert project.build(NOW, now="pinned") == {NOW}
        assert project.build(NOW, now="pinned") == set()

    def it_keeps_the_daemon(self, project: Project):
        def pid():
            status = project.buck2("status")
            return [line for line in status.splitlines() if '"pid"' in line]

        _ = project.build(NOW, now="1")
        before = pid()
        _ = project.build(NOW, now="2")
        assert before
        assert pid() == before

    def it_fails_without_the_wrapper(self, project: Project):
        buck2 = project.run("mise", "which", "buck2").stdout.strip()
        result = project.run(buck2, "build", HOURLY)
        assert result.returncode != 0
        assert "clock.now is unset: use bin/buck2" in result.stderr


def leave(_: Path):
    pass


def touch(path: Path):
    path.touch()


def change_date(path: Path):
    _ = path.write_text("VERSION=1\nBUILD_DATE=2\n")


def change_version(path: Path):
    _ = path.write_text("VERSION=2\nBUILD_DATE=1\n")


def change_version_keeping_mtime(path: Path):
    before = path.stat()
    change_version(path)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert path.stat().st_size == before.st_size


class DescribeExternalFile:
    @pytest.mark.parametrize(
        ("edit", "expected"),
        [
            (leave, {NOW, RELEASE_STAT}),
            (touch, {NOW, RELEASE_STAT, RELEASE}),
            (change_date, {NOW, RELEASE_STAT, RELEASE, VERSION}),
            (change_version, {NOW, RELEASE_STAT, RELEASE, VERSION, BANNER}),
            (
                change_version_keeping_mtime,
                {NOW, RELEASE_STAT, RELEASE, VERSION, BANNER},
            ),
        ],
    )
    def it_reruns_only_what_the_edit_reaches(
        self, project: Project, edit: Callable[[Path], None], expected: set[str]
    ):
        release = project.outside / "release.txt"
        _ = release.write_text("VERSION=1\nBUILD_DATE=1\n")
        assert project.output(BANNER) == "app v1\n"
        edit(release)
        assert project.build(BANNER) == expected
        version = 2 if BANNER in expected else 1
        assert project.output(BANNER) == f"app v{version}\n"

    def it_notices_a_file_appear_and_disappear(self, project: Project):
        path = project.outside / "sometimes"
        project.write_package(
            "probe",
            probe(f": $(location :stamp); cat {path} > $OUT || echo none > $OUT")
            + f'external_file("stamp", "{path}")',
        )
        everything = {NOW, STAMP_STAT, STAMP, PROBE}
        assert project.build(PROBE) == everything
        assert project.output(PROBE) == "none\n"
        _ = path.write_text("here\n")
        assert project.build(PROBE) == everything
        assert project.output(PROBE) == "here\n"
        path.unlink()
        assert project.build(PROBE) == everything
        assert project.output(PROBE) == "none\n"

    def it_refuses_a_directory(self, project: Project):
        project.write_package(
            "probe", probe("true") + 'external_file("stamp", "../out-of-tree")'
        )
        assert project.run("bin/buck2", "build", STAMP).returncode != 0


class DescribeExternalStamp:
    def it_tracks_the_output_of_a_command(self, project: Project):
        tool = project.outside / "tool"
        project.write_package(
            "probe",
            probe("cat $(location :stamp) > $OUT")
            + f'external_stamp("stamp", "command -v {tool} || echo absent")',
        )
        assert project.build(PROBE) == {NOW, STAMP, PROBE}
        assert project.build(PROBE) == {NOW, STAMP}
        _ = tool.write_text("#!/bin/sh\n")
        tool.chmod(0o755)
        assert project.build(PROBE) == {NOW, STAMP, PROBE}
        assert project.output(PROBE) == f"{tool}\n"


class DescribeBuck2WithoutNow:
    """The staleness that now.txt works around.

    A failure here means buck2 has learned to see these edits, and that
    now.txt may no longer be needed.
    """

    def it_misses_edits_to_an_undeclared_file(self, project: Project):
        path = project.outside / "file"
        _ = path.write_text("old\n")
        project.write_package("probe", probe("cat ../out-of-tree/file > $OUT"))
        assert project.output(PROBE) == "old\n"
        _ = path.write_text("new\n")
        assert project.output(PROBE) == "old\n"

    def it_misses_edits_through_a_symlink(self, project: Project):
        path = project.outside / "file"
        _ = path.write_text("old\n")
        project.write_package("probe", probe("cat $SRCS > $OUT", srcs='["link"]'))
        (project.workspace / "probe/link").symlink_to(path)
        assert project.output(PROBE) == "old\n"
        _ = path.write_text("new\n")
        assert project.output(PROBE) == "old\n"

    def it_misses_edits_to_an_included_config_file(self, project: Project):
        # Any change to a -c value, such as now, makes buck2 reread includes.
        path = project.outside / "file"
        if "=" in str(path):
            pytest.skip("buck2 cannot include a config file whose path contains '='")
        _ = path.write_text("value = old\n")
        with (project.workspace / ".buckconfig").open("a") as buckconfig:
            _ = buckconfig.write(f"\n[probe]\n<file:{path}>\n")
        project.write_package(
            "probe",
            """genrule(
                name="probe",
                out="o",
                cmd="echo {} > $OUT".format(read_config("probe", "value")),
            )""",
        )
        assert project.output(PROBE, now="pinned") == "old\n"
        _ = path.write_text("value = new\n")
        assert project.output(PROBE, now="pinned") == "old\n"


class DescribeWrapper:
    @pytest.mark.parametrize("command", ["targets", "uquery", "cquery"])
    def it_passes_now_to_queries(self, project: Project, command: str):
        output = project.buck2(
            command, NOW, "--output-attribute", "^cmd$", env={"NOW": "sentinel"}
        )
        assert "sentinel" in output

    def it_passes_shellcheck(self):
        _ = subprocess.run(["shellcheck", POC / "workspace/bin/buck2"], check=True)
