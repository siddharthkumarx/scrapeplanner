"""What a new user meets when something is wrong: a plain sentence that says what to do
next, never a traceback, and never a plan for something that is no web page."""

from __future__ import annotations

import io
import json
import re
import socket
import ssl
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from rich.console import Console
from typer.testing import CliRunner

from scrapeplanner import cli
from scrapeplanner.address import InvalidURL, network_problem, normalize_url
from scrapeplanner.analyze import Options, analyze
from scrapeplanner.detectors.content import classify
from scrapeplanner.models import Report
from scrapeplanner.output.terminal import NARROW, render
from tests.sitekit import Route, transport

HTML = {"content-type": "text/html; charset=utf-8"}
ROBOTS: Route = (200, {"content-type": "text/plain"}, "User-agent: *\nAllow: /\n")


def run(body: str | bytes, content_type: str, url: str = "https://site.test/x") -> Report:
    routes: dict[str, Route] = {
        "https://site.test/robots.txt": ROBOTS,
        url: (200, {"content-type": content_type}, body),
    }
    return analyze(url, Options(), transport=transport(routes), sleep=lambda _: None)


# -- the address ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "says"),
    [
        ("", "no address given"),
        ("https//shop.test/a", "Did you mean https://shop.test/a"),
        ("https:/shop.test/a", "Did you mean https://shop.test/a"),
        ("http;//shop.test/a", "Did you mean http://shop.test/a"),
        ("htps://shop.test/a", "Did you mean https://shop.test/a"),
        ("ftp://shop.test/a", "starts with https:// or http://"),
        ("file:///etc/hosts", "starts with https:// or http://"),
        ("shops near me", "a space in the host name"),
        ("https://shop..test/", "two dots in a row"),
        ("https://shop.test:99999/", "from 1 to 65535"),
        ("https://" + "a" * 64 + ".test/", "too long"),
        ("https://[::1/", "is not a web address"),
        ("https://", "no host name"),
    ],
)
def test_a_mistyped_address_is_explained(typed: str, says: str) -> None:
    with pytest.raises(InvalidURL) as caught:
        normalize_url(typed)
    assert says in str(caught.value)


@pytest.mark.parametrize(
    ("typed", "url"),
    [
        ("shop.test", "https://shop.test/"),
        (" HTTPS://Shop.test/A?b=1#c ", "https://shop.test/A?b=1"),
        ("http://127.0.0.1:8000", "http://127.0.0.1:8000/"),
        ("http://[::1]:8000/", "http://[::1]:8000/"),
        ("https.shop.test/", "https://https.shop.test/"),
        ("https://shop.test./", "https://shop.test./"),
    ],
)
def test_a_good_address_stays_as_typed(typed: str, url: str) -> None:
    assert normalize_url(typed) == url


# -- no answer --------------------------------------------------------------------------


def _wrapped(message: str, cause: BaseException) -> httpx.ConnectError:
    error = httpx.ConnectError(message)
    error.__cause__ = cause
    return error


@pytest.mark.parametrize(
    ("error", "url", "what", "advice"),
    [
        (
            _wrapped("[Errno -3]", socket.gaierror(-3, "Temporary failure in name resolution")),
            "https://a.test/",
            "no site of that name",
            "spelling",
        ),
        (
            httpx.ConnectError("[Errno 11001] getaddrinfo failed"),
            "https://a.test/",
            "no site of that name",
            "online",
        ),
        (
            _wrapped("[SSL]", ssl.SSLError(1, "[SSL: WRONG_VERSION_NUMBER] wrong version number")),
            "https://a.test/page",
            "does not answer over https",
            "http://a.test/page",
        ),
        (
            httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired"),
            "https://a.test/",
            "certificate",
            "browser",
        ),
        (
            httpx.ConnectError("[SSL: SSLV3_ALERT_HANDSHAKE_FAILURE]"),
            "https://a.test/",
            "no secure connection",
            "browser",
        ),
        (
            _wrapped("x", ConnectionRefusedError(111, "Connection refused")),
            "http://a.test/",
            "nothing answers at a.test",
            "https://",
        ),
        (httpx.ReadTimeout("t"), "https://a.test/", "within 15 seconds", "--timeout 30"),
        (httpx.RemoteProtocolError("x"), "https://a.test/", "broke off", "Try again"),
        (httpx.ConnectError(""), "https://a.test/", "ConnectError", "online"),
    ],
)
def test_no_answer_is_explained(error: Exception, url: str, what: str, advice: str) -> None:
    happened, then = network_problem(error, url, 15.0)
    assert what in happened
    assert advice in then


def _failing(error: Callable[[httpx.Request], Exception]) -> Report:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt" and "page" in str(request.url.host):
            return httpx.Response(404)
        raise error(request)

    host = "page.test" if error is READ_TIMEOUT else "gone.test"
    return analyze(f"https://{host}/", transport=httpx.MockTransport(handler), sleep=lambda _: None)


def READ_TIMEOUT(request: httpx.Request) -> Exception:  # noqa: N802 (a named case)
    return httpx.ReadTimeout("timed out", request=request)


def test_without_a_connection_no_robots_rule_is_claimed(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)

    def no_name(request: httpx.Request) -> Exception:
        return httpx.ConnectError("[Errno -2] Name or service not known", request=request)

    report = _failing(no_name)
    assert report.plan.verdict == "unknown"
    assert report.robots.paths == {}
    assert not any("robots.txt disallows" in risk for risk in report.plan.risks)
    assert any("spelling" in step for step in report.plan.next_steps)
    assert not any("proxy" in step for step in report.plan.next_steps)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:3128")
    assert any("proxy" in step for step in _failing(no_name).plan.next_steps)


def test_a_page_that_never_answers_says_how_to_wait_longer() -> None:
    report = _failing(READ_TIMEOUT)
    assert report.plan.verdict == "unknown"
    assert any("no answer within 15 seconds" in risk for risk in report.plan.risks)
    assert any("--timeout 30" in step for step in report.plan.next_steps)


def test_a_redirect_to_a_host_no_resolver_takes_does_not_end_the_run() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "site.test":
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(302, headers={"location": "https://a..b/"})
        raise UnicodeEncodeError("idna", "a..b", 2, 3, "label empty")

    report = analyze(
        "https://site.test/", transport=httpx.MockTransport(handler), sleep=lambda _: None
    )
    assert report.plan.verdict in ("unknown", "not_a_fit")


# -- not a web page ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "content_type", "label"),
    [
        (b"%PDF-1.7\n1 0 obj", "application/pdf", "a PDF document"),
        (b"%PDF-1.7\n1 0 obj", "text/html", "a PDF document"),
        (b"\x89PNG\r\n\x1a\n\0\0", "image/png", "an image"),
        (b"PK\x03\x04zzzz", "application/octet-stream", "a ZIP archive or an office document"),
        (b"U" * 900, "application/zip", "a ZIP archive"),
        (b"a;b\n1;2\n", "text/csv", "a CSV table"),
        (b"plain words", "text/plain", "a file of type text/plain"),
        (b"\x01\x02", "", "not a web page"),
        (b'<?xml version="1.0"?><urlset></urlset>', "application/xml", "a sitemap"),
    ],
)
def test_a_file_is_never_planned_for_a_browser(body: bytes, content_type: str, label: str) -> None:
    assert classify(content_type, body, body.decode("latin-1")).label == label
    report = run(body, content_type)
    assert (report.plan.verdict, report.plan.recommended) == ("unknown", None)
    assert not any(method.usable for method in report.plan.methods)
    assert any("not a web page" in risk for risk in report.plan.risks)


def test_a_page_sent_without_a_type_is_still_a_page() -> None:
    page = "<!doctype html><html><body>" + "<p>words to read</p>" * 60 + "</body></html>"
    for content_type in ("", "text/plain", "application/octet-stream", "application/xhtml+xml"):
        assert classify(content_type, page.encode(), page).kind == "html", content_type


def test_an_address_that_answers_with_data_is_the_plan() -> None:
    data = json.dumps({"items": [{"name": f"thing {n}", "price": n} for n in range(30)]})
    report = run(data, "application/json")
    assert report.plan.recommended == "feed_api"
    assert report.requests_used == 2  # robots.txt and the address, nothing else
    feed = "<rss><channel>" + "<item><title>a</title></item>" * 12 + "</channel></rss>"
    report = run(feed, "application/rss+xml")
    assert report.plan.recommended == "feed_api"
    assert report.feeds.candidates[0].items_seen == 12


def test_a_page_above_the_size_cap_says_so() -> None:
    page = "<html><body>" + "<p>line of text</p>" * 300_000
    report = run(page, "text/html")
    assert any("only its first 5 MB was read" in risk for risk in report.plan.risks)


def test_an_empty_page_needs_no_browser() -> None:
    report = run("", "text/html")
    assert (report.plan.verdict, report.plan.recommended) == ("unknown", None)
    assert any("empty" in risk for risk in report.plan.risks)


# -- the console ------------------------------------------------------------------------


class _Console(io.TextIOWrapper):
    def __init__(self, encoding: str) -> None:
        super().__init__(io.BytesIO(), encoding=encoding)

    def written(self) -> bytes:
        self.flush()
        buffer = self.buffer
        assert isinstance(buffer, io.BytesIO)
        return buffer.getvalue()


PAGE = "<html><head><title>日本 “Preis” 5 €</title></head><body>" + "<p>価格 товар</p>" * 90


@pytest.mark.parametrize("encoding", ["ascii", "cp1252", "cp437", "utf-8"])
def test_every_console_gets_the_report(encoding: str, monkeypatch: pytest.MonkeyPatch) -> None:
    report = run(PAGE, "text/html; charset=utf-8")
    out = _Console(encoding)
    monkeypatch.setattr(sys, "stdout", out)
    cli._tolerant(sys.stdout)
    render(report, Console(file=out, width=120))
    assert b"Verdict" in out.written()
    out = _Console(encoding)
    monkeypatch.setattr(sys, "stdout", out)
    out.write(cli._json_text(report))
    parsed = json.loads(out.written().decode("utf-8"))
    assert parsed["page"]["title"] == "日本 “Preis” 5 €"


def test_a_terminal_of_the_usual_width_gets_the_stacked_plan() -> None:
    assert NARROW > 80
    out = io.StringIO()
    render(run(PAGE, "text/html"), Console(file=out, width=80))
    lines = out.getvalue().splitlines()
    assert max(map(len, lines)) <= 80
    assert any(re.search(r"CSS selectors on server-rendered HTML", line) for line in lines)


# -- the options ------------------------------------------------------------------------


def invoke(*args: str) -> tuple[int, str]:
    """The exit code and the words. On GitHub the help is coloured, in the middle of a flag."""
    result = CliRunner().invoke(cli.app, list(args))
    return result.exit_code, re.sub(r"\x1b\[[0-9;]*m", "", result.output)


def test_no_address_shows_the_help() -> None:
    code, output = invoke()
    assert code in (0, 2)
    assert "--profile" in output
    assert "Traceback" not in output


def test_flags_do_not_look_as_if_they_took_a_value() -> None:
    lines = invoke("--help")[1].splitlines()
    assert not [line for line in lines if "--json" in line and "<bool>" in line]


def test_paths_that_cannot_be_written_are_named_before_any_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli, "analyze", lambda url, options: pytest.fail("a request was sent"))
    missing = tmp_path / "no such folder" / "profile.yaml"
    code, output = invoke("https://site.test/", "--profile", str(missing))
    assert code == cli.EXIT_USAGE
    assert "does not exist" in output
    (tmp_path / "file").write_text("x")
    code, output = invoke("https://site.test/", "--record", str(tmp_path / "file" / "sub"))
    assert code == cli.EXIT_USAGE
    assert "cannot write to" in output
    assert invoke("https://site.test/", "--delay", "inf")[0] == cli.EXIT_USAGE
    assert invoke("https://site.test/", "--timeout", "inf")[0] == cli.EXIT_USAGE


def test_a_profile_path_with_spaces(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    report = run(PAGE, "text/html")
    monkeypatch.setattr(cli, "analyze", lambda url, options: report)
    folder = tmp_path / "my own folder"
    folder.mkdir()
    code, _ = invoke("https://site.test/", "--profile", str(folder / "my profile.yaml"))
    assert code == 0
    assert (folder / "my profile.yaml").read_text("utf-8").startswith("# Starter profile")


def test_a_profile_that_fails_to_write_is_one_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Windows lets a folder look writable and then refuses the file."""
    monkeypatch.setattr(cli, "analyze", lambda url, options: run(PAGE, "text/html"))

    def refuse(self: Path, *args: object, **kwargs: object) -> int:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "write_text", refuse)
    code, output = invoke("https://site.test/", "--profile", str(tmp_path / "p.yaml"))
    assert code == cli.EXIT_FAILED
    assert "Permission denied" in output
    assert "Traceback" not in output


def test_ctrl_c_ends_with_a_sentence(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(url: str, options: Options) -> Report:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "analyze", interrupted)
    for extra in ((), ("--json",)):
        code, output = invoke("https://site.test/", *extra)
        assert code == cli.EXIT_INTERRUPTED
        assert "Ctrl+C" in output
