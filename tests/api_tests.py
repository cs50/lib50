import unittest
from unittest import mock
import os
import sys
import contextlib
import pathlib
import tempfile
import io
import re
import logging
import subprocess
import time
import termcolor
import pexpect
import requests

import lib50._api
import lib50.authentication
import lib50._errors

class TestGit(unittest.TestCase):
    def setUp(self):
        self.info_output = []

        self.old_info = lib50._api.logger.info
        self.old_debug = logging.debug

        lib50._api.logger.info = lambda msg : self.info_output.append(msg)

    def tearDown(self):
        lib50._api.logger.info = self.old_info
        lib50._api.logger.debug = self.old_debug

    def test_no_args(self):
        self.assertEqual(lib50._api.Git()("foo"), "git foo")
        self.assertEqual(self.info_output, [termcolor.colored("git foo", attrs=["bold"])])

    def test_arg(self):
        self.assertEqual(lib50._api.Git().set("bar")("foo"), "git bar foo")
        self.assertEqual(self.info_output, [termcolor.colored("git bar foo", attrs=["bold"])])

    def test_args(self):
        self.assertEqual(lib50._api.Git().set("baz")("foo"), "git baz foo")
        self.assertEqual(self.info_output, [termcolor.colored("git baz foo", attrs=["bold"])])

    def test_special_args_not_set(self):
        try:
            lib50._api.Git.work_tree = "bar"
            lib50._api.Git.git_dir = "baz"
            lib50._api.Git.cache = "qux"

            self.assertEqual(lib50._api.Git()("foo"), "git foo")
            self.assertEqual(self.info_output, [termcolor.colored("git foo", attrs=["bold"])])
        finally:
            lib50._api.Git.work_tree = ""
            lib50._api.Git.git_dir = ""
            lib50._api.Git.cache = ""

    def test_special_args(self):
        try:
            lib50._api.Git.working_area = "bar"
            lib50._api.Git.cache = "baz"

            git = lib50._api.Git().set(lib50._api.Git.working_area).set(lib50._api.Git.cache)
            self.assertEqual(git("foo"), "git bar baz foo")
            self.assertEqual(self.info_output, [termcolor.colored("git foo", attrs=["bold"])])
        finally:
            lib50._api.Git.working_area = ""
            lib50._api.Git.cache = ""

class TestSlug(unittest.TestCase):
    def test_wrong_format(self):
        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("/cs50/lib50/tests/bar")

        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("cs50/lib50/tests/bar/")

        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("/cs50/lib50/tests/bar/")

        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("cs50/problems2")

    def test_case(self):
        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("cs50/lib50/TESTS/bar")
        self.assertEqual(lib50._api.Slug("CS50/LiB50/tests/bar").slug, "cs50/lib50/tests/bar")

    def test_online(self):
        if os.environ.get("TRAVIS") == "true":
            self.skipTest("Cannot test online in travis.")

        slug = lib50._api.Slug("cs50/lib50/tests/bar")
        self.assertEqual(slug.slug, "cs50/lib50/tests/bar")
        self.assertEqual(slug.org, "cs50")
        self.assertEqual(slug.repo, "lib50")
        self.assertEqual(slug.branch, "tests")
        self.assertEqual(slug.problem, pathlib.Path("bar"))

    def test_wrong_slug_online(self):
        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("cs50/does/not/exist")

    def test_offline(self):
        try:
            old_local_path = lib50.get_local_path()
            old_wd = os.getcwd()
            temp_dir = tempfile.TemporaryDirectory()
            lib50.set_local_path(temp_dir.name)
            path = pathlib.Path(lib50.get_local_path()) / "foo" / "bar" / "baz"
            os.makedirs(path)

            os.chdir(pathlib.Path(lib50.get_local_path()) / "foo" / "bar")
            subprocess.check_output(["git", "init"])
            subprocess.check_output(["git", "config", "user.name", '"foo"'])
            subprocess.check_output(["git", "config", "user.email", '"bar@baz.com"'])
            subprocess.check_output(["git", "checkout", "-b", "main"])

            os.chdir(path)

            with open(".cs50.yaml", "w") as f:
                pass
            subprocess.check_output(["git", "add", ".cs50.yaml"])
            out = subprocess.check_output(["git", "commit", "-m", "\"qux\""])

            slug = lib50._api.Slug("foo/bar/main/baz", offline=True)
            self.assertEqual(slug.slug, "foo/bar/main/baz")
            self.assertEqual(slug.org, "foo")
            self.assertEqual(slug.repo, "bar")
            self.assertEqual(slug.branch, "main")
            self.assertEqual(slug.problem, pathlib.Path("baz"))
        finally:
            lib50.set_local_path(old_local_path)
            temp_dir.cleanup()
            os.chdir(old_wd)

    def test_wrong_slug_offline(self):
        with self.assertRaises(lib50._api.InvalidSlugError):
            lib50._api.Slug("cs50/does/not/exist", offline=True)

class TestProgressBar(unittest.TestCase):
    def test_progress(self):
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            with lib50._api.ProgressBar("foo", output_stream=sys.stdout):
                pass
        self.assertTrue("foo..." in f.getvalue())

    def test_progress_moving(self):
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            try:
                old_ticks_per_second = lib50._api.ProgressBar.TICKS_PER_SECOND
                lib50._api.ProgressBar.TICKS_PER_SECOND = 100
                with lib50._api.ProgressBar("foo", output_stream=sys.stdout):
                    time.sleep(.5)
            finally:
                lib50._api.ProgressBar.TICKS_PER_SECOND = old_ticks_per_second

        self.assertTrue("foo...." in f.getvalue())

    def test_disabled(self):
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            try:
                old_disabled = lib50._api.ProgressBar.DISABLED
                lib50._api.ProgressBar.DISABLED = True
                old_ticks_per_second = lib50._api.ProgressBar.TICKS_PER_SECOND
                lib50._api.ProgressBar.TICKS_PER_SECOND = 100
                with lib50._api.ProgressBar("foo", output_stream=sys.stdout):
                    time.sleep(.5)
            finally:
                lib50._api.ProgressBar.DISABLED = old_disabled
                lib50._api.ProgressBar.TICKS_PER_SECOND = old_ticks_per_second

        self.assertEqual("foo...\n", f.getvalue())

class TestPromptPassword(unittest.TestCase):
    @contextlib.contextmanager
    def replace_stdin(self):
        old = sys.stdin
        try:
            with tempfile.TemporaryFile() as stdin_f:
                sys.stdin = stdin_f
                sys.stdin.buffer = sys.stdin
                yield sys.stdin
        finally:
            sys.stdin = old

    @contextlib.contextmanager
    def mock_no_echo_stdin(self):
        @contextlib.contextmanager
        def mock():
            yield

        old = lib50.authentication._no_echo_stdin
        try:
            lib50.authentication._no_echo_stdin = mock
            yield mock
        finally:
            lib50._api.authentication = old

    def test_ascii(self):
        f = io.StringIO()
        with self.mock_no_echo_stdin(), self.replace_stdin(), contextlib.redirect_stdout(f):
            sys.stdin.write(bytes("foo\n".encode("utf8")))
            sys.stdin.seek(0)
            password = lib50.authentication._prompt_password()

        self.assertEqual(password, "foo")
        self.assertEqual(f.getvalue().count("*"), 3)

    def test_unicode(self):
        f = io.StringIO()
        with self.mock_no_echo_stdin(), self.replace_stdin(), contextlib.redirect_stdout(f):
            sys.stdin.write(bytes("↔♣¾€\n".encode("utf8")))
            sys.stdin.seek(0)
            password = lib50.authentication._prompt_password()

        self.assertEqual(password, "↔♣¾€")
        self.assertEqual(f.getvalue().count("*"), 4)

    def test_unicode_del(self):
        def resolve_backspaces(str):
            while True:
                temp = re.sub('.\b', '', str, count=1)
                if len(str) == len(temp):
                    return re.sub('\b+', '', temp)
                str = temp

        f = io.StringIO()
        with self.mock_no_echo_stdin(), self.replace_stdin(), contextlib.redirect_stdout(f):
            sys.stdin.write(bytes(f"↔{chr(127)}♣¾{chr(127)}€\n".encode("utf8")))
            sys.stdin.seek(0)
            password = lib50.authentication._prompt_password()

        self.assertEqual(password, "♣€")
        self.assertEqual(resolve_backspaces(f.getvalue()).count("*"), 2)


class TestValidateGitHubToken(unittest.TestCase):
    def test_valid_token(self):
        """Test that a valid token (200 response) does not raise an exception."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.ok = True
            # Should not raise
            lib50.authentication._validate_github_token("valid_token")

    def test_invalid_token_401(self):
        """Test that a 401 response raises InvalidTokenError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 401
            mock_get.return_value.ok = False
            with self.assertRaises(lib50._errors.InvalidTokenError):
                lib50.authentication._validate_github_token("invalid_token")

    def test_forbidden_token_403(self):
        """Test that a 403 response with rate limit remaining raises InvalidTokenError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 403
            mock_get.return_value.ok = False
            mock_get.return_value.headers = {"x-ratelimit-remaining": "4980"}
            with self.assertRaises(lib50._errors.InvalidTokenError):
                lib50.authentication._validate_github_token("forbidden_token")

    def test_rate_limited_403(self):
        """Test that a 403 response with an exhausted rate limit raises RateLimitError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 403
            mock_get.return_value.ok = False
            mock_get.return_value.headers = {
                "x-ratelimit-remaining": "0",
                "x-ratelimit-reset": "1700000000"
            }
            mock_get.return_value.json.return_value = {}
            with self.assertRaises(lib50._errors.RateLimitError):
                lib50.authentication._validate_github_token("valid_but_throttled_token")

    def test_rate_limit_error_carries_identity(self):
        """Test that the account id and request id are captured for support.

        Students report these failures by screenshot, so the message has to identify them
        without a follow-up question.
        """
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 403
            mock_get.return_value.ok = False
            mock_get.return_value.headers = {
                "x-ratelimit-remaining": "0",
                "x-github-request-id": "ABC1:2DEF:34567:89ABC:DEF012"
            }
            mock_get.return_value.json.return_value = {
                "message": "API rate limit exceeded for user ID 123456789."
            }
            with self.assertRaises(lib50._errors.RateLimitError) as cm:
                lib50.authentication._validate_github_token("valid_but_throttled_token")
            self.assertEqual(cm.exception.payload["user_id"], "123456789")
            self.assertEqual(cm.exception.payload["request_id"], "ABC1:2DEF:34567:89ABC:DEF012")

    def test_identify_reports_user_and_id(self):
        """Test that _identify() names the student, and stays quiet when it cannot."""
        with mock.patch.dict(os.environ, {"CS50_GH_USER": "student50",
                                          "RepositoryName": "123456789"}, clear=False):
            details = lib50.authentication._identify(request_id="REQ123")
            self.assertIn("user student50", details)
            self.assertIn("id 123456789", details)
            self.assertIn("request REQ123", details)

        # Outside a codespace the workspace name is not a numeric id, so omit it
        with mock.patch.dict(os.environ, {"CS50_GH_USER": "student50",
                                          "RepositoryName": "myproject"}, clear=False):
            self.assertNotIn("id ", lib50.authentication._identify())

    def test_identify_is_empty_without_context(self):
        """Test that _identify() adds nothing rather than a bare 'Details:' line."""
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(lib50.authentication._identify(), "")

    def test_secondary_rate_limited_403(self):
        """Test that a 403 response with retry-after raises RateLimitError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 403
            mock_get.return_value.ok = False
            mock_get.return_value.headers = {"retry-after": "60", "x-ratelimit-remaining": "42"}
            mock_get.return_value.json.return_value = {}
            with self.assertRaises(lib50._errors.RateLimitError):
                lib50.authentication._validate_github_token("valid_but_throttled_token")

    def test_rate_limit_error_reports_reset_time(self):
        """Test that RateLimitError tells the user when to retry, and copes without a reset."""
        error = lib50._errors.RateLimitError(reset="1700000000")
        self.assertIn("try again after", str(error))
        self.assertEqual(error.payload["reset"], "1700000000")
        self.assertIn("rate limit", str(lib50._errors.RateLimitError()))
        self.assertIn("rate limit", str(lib50._errors.RateLimitError(reset="not-a-timestamp")))

    def test_other_http_error(self):
        """Test that other HTTP errors (e.g., 500) raise ConnectionError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.return_value.status_code = 500
            mock_get.return_value.ok = False
            with self.assertRaises(lib50._errors.ConnectionError):
                lib50.authentication._validate_github_token("some_token")

    def test_timeout(self):
        """Test that a timeout raises ConnectionError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.side_effect = requests.exceptions.Timeout()
            with self.assertRaises(lib50._errors.ConnectionError):
                lib50.authentication._validate_github_token("some_token")

    def test_request_exception(self):
        """Test that a request exception raises ConnectionError."""
        with mock.patch("lib50.authentication.requests.get") as mock_get:
            mock_get.side_effect = requests.exceptions.RequestException("Network error")
            with self.assertRaises(lib50._errors.ConnectionError):
                lib50.authentication._validate_github_token("some_token")


class TestNetworkTimeouts(unittest.TestCase):
    def test_get_content_passes_timeout(self):
        with mock.patch("lib50._api.requests.get") as mock_get:
            mock_get.return_value.ok = True
            mock_get.return_value.content = b"foo"
            self.assertEqual(lib50._api.get_content("cs50", "lib50", "main", "bar/.cs50.yml"), b"foo")
            self.assertEqual(mock_get.call_args.kwargs["timeout"], (lib50._api.CONNECT_TIMEOUT, lib50._api.READ_TIMEOUT))

    def test_get_content_timeout_is_connection_error(self):
        with mock.patch("lib50._api.requests.get", side_effect=requests.exceptions.ConnectTimeout()), \
             mock.patch("lib50._api.check_github_status"):
            with self.assertRaises(lib50._errors.ConnectionError):
                lib50._api.get_content("cs50", "lib50", "main", "bar/.cs50.yml")

    def test_get_content_ssl_error_still_reported_as_such(self):
        with mock.patch("lib50._api.requests.get", side_effect=requests.exceptions.SSLError("bad cert")):
            with self.assertRaises(lib50._errors.ConnectionError) as cm:
                lib50._api.get_content("cs50", "lib50", "main", "bar/.cs50.yml")
            self.assertIn("SSL", str(cm.exception))

    def test_check_github_status_passes_timeout(self):
        with mock.patch("lib50._api.requests.get") as mock_get:
            mock_get.return_value.ok = True
            mock_get.return_value.json.return_value = {"components": []}
            lib50._api.check_github_status()
            self.assertEqual(mock_get.call_args.kwargs["timeout"], (lib50._api.CONNECT_TIMEOUT, lib50._api.READ_TIMEOUT))

    def test_check_github_status_timeout_is_connection_error(self):
        with mock.patch("lib50._api.requests.get", side_effect=requests.exceptions.ReadTimeout()):
            with self.assertRaises(lib50._errors.ConnectionError):
                lib50._api.check_github_status()

    def test_check_github_status_ignores_unrelated_components(self):
        with mock.patch("lib50._api.requests.get") as mock_get:
            mock_get.return_value.ok = True
            mock_get.return_value.json.return_value = {"components": [
                {"name": "Pull Requests", "status": "major_outage"},
                {"name": "Actions", "status": "partial_outage"},
                {"name": "Git Operations", "status": "operational"},
                {"name": "API Requests", "status": "operational"},
            ]}
            lib50._api.check_github_status()

    def test_check_github_status_reports_relevant_component(self):
        with mock.patch("lib50._api.requests.get") as mock_get:
            mock_get.return_value.ok = True
            mock_get.return_value.json.return_value = {"components": [
                {"name": "Pull Requests", "status": "operational"},
                {"name": "Git Operations", "status": "degraded_performance"},
            ]}
            with self.assertRaises(lib50._errors.ConnectionError) as cm:
                lib50._api.check_github_status()
            self.assertIn("Git Operations", str(cm.exception))


class TestCommandTimeouts(unittest.TestCase):
    def test_run_times_out_and_kills(self):
        pids = []
        original_init = lib50._api._IdleTimeoutSpawn.__init__

        def record_pid(child, *args, **kwargs):
            original_init(child, *args, **kwargs)
            pids.append(child.pid)

        start = time.time()
        with mock.patch.object(lib50._api._IdleTimeoutSpawn, "__init__", record_pid):
            with self.assertRaises(lib50._errors.TimeoutError) as cm:
                lib50._api.run("sleep 30", timeout=0.5)
        self.assertLess(time.time() - start, 5)
        self.assertEqual(cm.exception.args, (0.5,))
        self.assertEqual(len(pids), 1)
        with self.assertRaises(ProcessLookupError):
            os.kill(pids[0], 0)

    def test_spawn_exit_times_out_and_kills(self):
        with self.assertRaises(lib50._errors.TimeoutError):
            with lib50._api.spawn("sleep 30", quiet=True, timeout=0.5) as child:
                pass
        self.assertFalse(child.isalive())

    def test_default_is_command_timeout(self):
        with mock.patch.object(lib50._api, "COMMAND_IDLE_TIMEOUT", 0.5):
            with self.assertRaises(lib50._errors.TimeoutError) as cm:
                lib50._api.run("sleep 30")
        self.assertEqual(cm.exception.args, (0.5,))

    def test_run_authenticated_default_is_command_timeout(self):
        user = lib50.authentication.User(name="foo", repo="bar", org="baz")
        with mock.patch.object(lib50._api, "COMMAND_IDLE_TIMEOUT", 0.5):
            with self.assertRaises(lib50._errors.TimeoutError) as cm:
                lib50.authentication.run_authenticated(user, "sleep 30")
        self.assertEqual(cm.exception.args, (0.5,))

    def test_timeout_is_idle_not_total(self):
        timeout, interval, count = 0.5, 0.3, 4
        self.assertLess(interval, timeout)
        self.assertGreater(count * interval, timeout)
        command = f"sh -c 'for i in $(seq {count}); do echo $i; sleep {interval}; done'"
        self.assertEqual(lib50._api.run(command, timeout=timeout), "\n".join(str(i) for i in range(1, count + 1)))

    def test_pattern_found_after_idle_windows(self):
        with lib50._api.spawn("sh -c 'echo a; sleep 0.3; echo b; sleep 0.3; echo READY; echo tail'", quiet=True, timeout=0.5) as child:
            self.assertEqual(child.expect(["READY", pexpect.EOF]), 0)
            self.assertEqual(child.before.replace("\r\n", "\n").strip(), "a\nb")
            self.assertEqual(child.read().strip(), "tail")


class TestTimedOutCommands(unittest.TestCase):
    """What a student sees, and what lib50 does next, when a command is stopped for being silent too long"""

    def setUp(self):
        self.user = lib50.authentication.User(name="foo", repo="bar", org="baz")
        working_area = mock.patch.object(lib50._api.Git, "working_area", "-C foo", create=True)
        working_area.start()
        self.addCleanup(working_area.stop)

    def test_message_is_a_sentence(self):
        error = lib50._errors.TimeoutError(120)
        self.assertEqual(error.args, (120,))
        self.assertIn("120 seconds", str(error))
        self.assertIn("githubstatus.com", str(error))

    def test_own_message_is_kept(self):
        self.assertEqual(str(lib50._errors.TimeoutError("foo")), "foo")
        self.assertEqual(str(lib50._errors.TimeoutError()), "")

    def test_upload_may_be_silent_for_longer(self):
        with mock.patch("lib50._api.run") as run, mock.patch("lib50._api.run_authenticated") as run_authenticated:
            lib50._api.upload("branch", self.user, "tool", {})
        self.assertGreater(lib50._api.QUIET_COMMAND_IDLE_TIMEOUT, lib50._api.COMMAND_IDLE_TIMEOUT)
        commit, = [c for c in run.call_args_list if " commit " in c.args[0]]
        self.assertEqual(commit.kwargs, {"timeout": lib50._api.QUIET_COMMAND_IDLE_TIMEOUT})
        push, = run_authenticated.call_args_list
        self.assertIn(" push origin ", push.args[1])
        self.assertEqual(push.kwargs, {"timeout": lib50._api.QUIET_COMMAND_IDLE_TIMEOUT})

    def test_timed_out_upload_may_have_arrived(self):
        with mock.patch("lib50._api.run"), \
             mock.patch("lib50._api.run_authenticated", side_effect=lib50._errors.TimeoutError(600)):
            with self.assertRaises(lib50._errors.TimeoutError) as cm:
                lib50._api.upload("branch", self.user, "tool", {})
        self.assertIn("10 minutes", str(cm.exception))
        self.assertIn("may have arrived", str(cm.exception))
        self.assertIn(lib50._api.AUTH_URL, str(cm.exception))

    def test_timed_out_clone_is_not_blamed_on_credentials(self):
        with mock.patch("lib50._api.run"), \
             mock.patch("lib50._api.run_authenticated", side_effect=lib50._errors.TimeoutError(120)) as run_authenticated:
            with self.assertRaises(lib50._errors.TimeoutError):
                with lib50._api.prepare("tool", "branch", self.user, []):
                    pass
        self.assertEqual(run_authenticated.call_count, 1)

    def test_failed_clone_is_still_blamed_on_credentials(self):
        with mock.patch("lib50._api.run"), \
             mock.patch("lib50._api.run_authenticated", side_effect=lib50._errors.Error()) as run_authenticated:
            with self.assertRaisesRegex(lib50._errors.Error, "personal access token"):
                with lib50._api.prepare("tool", "branch", self.user, []):
                    pass
        self.assertEqual(run_authenticated.call_count, 2)

    def test_timed_out_download_is_a_connection_error(self):
        def run(command, *args, **kwargs):
            if " fetch " in command:
                raise lib50._errors.TimeoutError(120)

        slug = mock.Mock(org="foo", repo="bar", branch="baz", origin="https://github.com/foo/bar")
        with mock.patch("lib50._api.Slug", return_value=slug), mock.patch("lib50._api.run", side_effect=run):
            with self.assertRaises(lib50._errors.ConnectionError) as cm:
                lib50._api.local("foo/bar/baz/qux")
        self.assertIn("120 seconds", str(cm.exception))

    def test_silent_sign_in_is_followed_by_a_prompt(self):
        timeouts = {}

        @contextlib.contextmanager
        def spawn(command, quiet=False, timeout=None):
            child = mock.MagicMock()
            if "credential fill" in command:
                timeouts["fill"] = timeout
                child.expect.side_effect = pexpect.TIMEOUT("foo")
            yield child

        with mock.patch.dict(os.environ), \
             mock.patch("lib50._api.spawn", spawn), \
             mock.patch("lib50.authentication._prompt_username", return_value="foo"), \
             mock.patch("lib50.authentication._prompt_password", return_value="bar"), \
             contextlib.redirect_stdout(io.StringIO()):
            for name in ("CS50_GH_USER", "CS50_TOKEN", "CODESPACES"):
                os.environ.pop(name, None)
            with lib50.authentication._authenticate_https("org") as user:
                self.assertEqual(user.name, "foo")
        self.assertEqual(timeouts["fill"], lib50._api.QUIET_COMMAND_IDLE_TIMEOUT)

    def test_run_authenticated_uses_its_timeout(self):
        with mock.patch.object(lib50._api, "COMMAND_IDLE_TIMEOUT", 5):
            with self.assertRaises(lib50._errors.TimeoutError) as cm:
                lib50.authentication.run_authenticated(self.user, "sleep 30", timeout=0.5)
        self.assertEqual(cm.exception.args, (0.5,))

    def test_offline_without_a_finished_download(self):
        with tempfile.TemporaryDirectory() as path, mock.patch("lib50._api.get_local_path", return_value=pathlib.Path(path)):
            subprocess.check_output(["git", "init", "-q", os.path.join(path, "foo", "bar")])
            with self.assertRaises(lib50._errors.InvalidSlugError):
                lib50._api.Slug("foo/bar/baz/qux", offline=True)


class TestGetLocalSlugs(unittest.TestCase):
    def setUp(self):
        self.old_path = lib50.get_local_path()
        self.temp_dir = tempfile.TemporaryDirectory()
        lib50.set_local_path(self.temp_dir.name)
        path = lib50.get_local_path() / "foo" / "bar" / "baz"
        os.makedirs(path)
        with open(path / ".cs50.yml", "w") as f:
            f.write("foo50: true\n")
        pexpect.run(f"git -C {path.parent.parent} init")
        pexpect.run(f'git -C {path.parent.parent} config user.name "foo"')
        pexpect.run(f'git -C {path.parent.parent} config user.email "bar@baz.com"')
        pexpect.run(f"git -C {path.parent.parent} checkout -b main")
        pexpect.run(f"git -C {path.parent.parent} add .")
        pexpect.run(f"git -C {path.parent.parent} commit -m \"message\"")

    def tearDown(self):
        self.temp_dir.cleanup()
        lib50.set_local_path(self.old_path)

    def _add_problem(self, *parts):
        """Create another problem dir (with a foo50 config) in the existing repo."""
        path = lib50.get_local_path() / "foo" / "bar" / pathlib.Path(*parts)
        os.makedirs(path)
        with open(path / ".cs50.yml", "w") as f:
            f.write("foo50: true\n")

    def test_one_local_slug(self):
        slugs = list(lib50.get_local_slugs("foo50"))
        self.assertEqual(len(slugs), 1)
        self.assertEqual(slugs[0], "foo/bar/main/baz")

    def test_similar_to_exact_match(self):
        slugs = list(lib50.get_local_slugs("foo50", similar_to="foo/bar/main/baz"))
        self.assertEqual(slugs, ["foo/bar/main/baz"])

    def test_similar_to_ranks_by_similarity(self):
        self._add_problem("qux")
        self._add_problem("quux")

        slugs = list(lib50.get_local_slugs("foo50", similar_to="foo/bar/main/bazz"))

        self.assertEqual(len(slugs), 3)
        self.assertEqual(slugs[0], "foo/bar/main/baz")
        self.assertEqual(sorted(slugs[1:]), ["foo/bar/main/quux", "foo/bar/main/qux"])

    def test_similar_to_typo(self):
        self._add_problem("qux")

        slugs = list(lib50.get_local_slugs("foo50", similar_to="foo/bar/main/bza"))

        self.assertEqual(slugs[0], "foo/bar/main/baz")


if __name__ == '__main__':
    unittest.main()
