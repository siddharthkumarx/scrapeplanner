"""Command line: ``scrapeplanner URL [--json] [--profile PATH] ...``."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Annotated, TextIO

import typer
from rich.console import Console
from rich.text import Text

from scrapeplanner import __version__, config
from scrapeplanner.address import InvalidURL
from scrapeplanner.analyze import Options, analyze
from scrapeplanner.models import Report
from scrapeplanner.output.json_out import to_json
from scrapeplanner.output.profile import to_yaml
from scrapeplanner.output.terminal import render

EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130
EXIT_CODES = {"good": 0, "caution": 0, "unknown": 3, "not_a_fit": 4}
"""0: a plan (good fit, or possible with care); 1: the run failed; 2: a bad URL or option;
3: unknown, nothing to plan from (no connection, the page not served); 4: not a fit
(blocked, challenged, or disallowed by robots.txt). The report is printed in every case
but 1 and 2. 130: stopped with Ctrl+C."""

app = typer.Typer(
    add_completion=False,
    help=(
        "Report the cheapest reliable, polite way to collect a site's data. "
        f"Makes at most {config.MAX_REQUESTS} requests by default, reads robots.txt "
        "first and stops at the first block."
    ),
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"scrapeplanner {__version__}")
        raise typer.Exit()


def _error(err: Console, message: str) -> None:
    err.print(Text.assemble(("error:", "red"), f" {message}"), soft_wrap=True)


def _utf8(stream: TextIO) -> bool:
    return (getattr(stream, "encoding", None) or "").lower().replace("-", "") in ("utf8", "utf8sig")


def _tolerant(stream: TextIO) -> None:
    """A console that cannot show a character shows "?" for it; it never ends the run."""
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None and not _utf8(stream):
        reconfigure(errors="replace")


def _json_text(report: Report) -> str:
    """The report as JSON; pure ASCII (``\\uXXXX``) where the output is not UTF-8, so that a
    redirect to a file on any console gives a valid document."""
    text = to_json(report)
    if _utf8(sys.stdout):
        return text
    return json.dumps(json.loads(text), indent=2, ensure_ascii=True) + "\n"


def _unwritable(profile: Path) -> str | None:
    """Why the profile cannot be written, checked before any request is sent."""
    folder = profile.parent.resolve()
    if not folder.is_dir():
        return f"cannot write {profile}: the folder {folder} does not exist. Create it first"
    if not os.access(folder, os.W_OK):
        return f"cannot write {profile}: no permission to write in {folder}"
    return None


def _write_profile(profile: Path, report: Report, err: Console) -> bool:
    try:
        profile.write_text(to_yaml(report), encoding="utf-8")
    except OSError as exc:
        _error(err, f"cannot write {profile}: {exc.strerror or exc}")
        return False
    err.print(Text(f"profile written to {profile}"), soft_wrap=True)
    return True


@app.command(no_args_is_help=True)
def run(
    url: Annotated[
        str,
        typer.Argument(
            metavar="URL", show_default=False, help="Page to analyse: a homepage or a listing."
        ),
    ],
    json_output: Annotated[
        bool,
        typer.Option("--json", metavar="", help="Print the full report as JSON instead of text."),
    ] = False,
    profile: Annotated[
        Path | None,
        typer.Option(
            "--profile",
            help="Write a starter profile.yaml to this path.",
            dir_okay=False,
            writable=True,
        ),
    ] = None,
    items: Annotated[
        int, typer.Option("--items", min=1, help="Number of records to estimate for.")
    ] = config.DEFAULT_ITEMS,
    max_requests: Annotated[
        int,
        typer.Option(
            "--max-requests",
            min=1,
            max=config.MAX_REQUESTS_CAP,
            help="Request budget for this run (every redirect hop counts).",
        ),
    ] = config.MAX_REQUESTS,
    delay: Annotated[
        float,
        typer.Option(
            "--delay",
            min=1.0,
            max=config.MAX_SECONDS_OPTION,
            help="Seconds between requests (robots crawl-delay wins if larger).",
        ),
    ] = config.DELAY_SECONDS,
    timeout: Annotated[
        float,
        typer.Option(
            "--timeout",
            min=1.0,
            max=config.MAX_SECONDS_OPTION,
            help="Per-request timeout in seconds.",
        ),
    ] = config.TIMEOUT_SECONDS,
    record: Annotated[
        Path | None,
        typer.Option(
            "--record",
            file_okay=False,
            help="Save every HTTP exchange to this directory (for tests).",
        ),
    ] = None,
    version: Annotated[
        bool | None,
        typer.Option(
            "--version", metavar="", callback=_version, is_eager=True, help="Show the version."
        ),
    ] = None,
) -> None:
    """Analyse URL and print a collection plan."""
    options = Options(
        items=items, max_requests=max_requests, delay=delay, timeout=timeout, record_dir=record
    )
    err = Console(stderr=True)
    if profile is not None and (why := _unwritable(profile)) is not None:
        _error(err, why)
        raise typer.Exit(EXIT_USAGE)
    if record is not None:
        try:
            record.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            _error(err, f"cannot write to {record}: {exc.strerror or exc}")
            raise typer.Exit(EXIT_USAGE) from exc
    try:
        if not json_output:
            status = Text(f"Analysing {url} (polite: {delay:g}s between requests)")
            with err.status(status):
                report = analyze(url, options)
        else:
            report = analyze(url, options)
    except InvalidURL as exc:
        _error(err, str(exc))
        raise typer.Exit(EXIT_USAGE) from exc
    except KeyboardInterrupt:
        err.print("stopped with Ctrl+C: no report. Run the same command again to start over")
        raise typer.Exit(EXIT_INTERRUPTED) from None
    except Exception as exc:  # last resort: one line, never a traceback (audit P-15)
        _error(
            err,
            f"the run failed ({type(exc).__name__}: {str(exc)[:200]}); please report it"
            f" at {config.PROJECT_URL}/issues",
        )
        raise typer.Exit(EXIT_FAILED) from exc
    if json_output:
        sys.stdout.write(_json_text(report))
    else:
        render(report, Console())
    if profile is not None and not _write_profile(profile, report, err):
        raise typer.Exit(EXIT_FAILED)
    raise typer.Exit(EXIT_CODES[report.plan.verdict])


def main() -> None:
    _tolerant(sys.stdout)
    _tolerant(sys.stderr)
    app()
