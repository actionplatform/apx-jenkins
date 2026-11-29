import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from action_platform import Config
from action_platform.abc.ci_runner import LOG_WINDOW, Stage, stage_tuples
from action_platform.core.context import Cause, Change, Context, RunRef
from action_platform.core.exception import DeployError, ProviderError
from action_platform.providers.ci import build_ci_runner

from apx_jenkins.runner import JenkinsRunner
from tests.fake import BASE, FakeJenkins

STARTED = 1795502400777


def world() -> FakeJenkins:
    fake = FakeJenkins()
    fake.folder("team")
    fake.job("team/app", "blue")
    fake.run(
        "team/app",
        7,
        "SUCCESS",
        ["Started by user ana"],
        ["Cloning", "Building", "Finished: SUCCESS"],
        params={"RELEASE_TAG": "v1.2.0"},
        changes=[("abc1234", "Ana Lima", "feat: ship it")],
    )
    fake.run("team/app", 8, None, ["Started by timer"], ["Cloning"])
    fake.stage("team/app", 7, "6", "Build", "SUCCESS", log="built\n")
    fake.stage("team/app", 7, "12", "Deploy", "SUCCESS", log="deployed\n")
    fake.stage("team/app", 8, "6", "Build", "IN_PROGRESS", log="compiling")
    return fake


class Runs(unittest.TestCase):
    def setUp(self):
        self.fake = world()
        self.ci = JenkinsRunner(http=self.fake)

    def test_a_run_carries_parameters_causes_and_changes(self):
        run = self.ci.run("team/app", 7)

        self.assertEqual((run.number, run.status, run.branch), (7, "success", "main"))
        self.assertEqual(run.parameters, {"RELEASE_TAG": "v1.2.0"})
        self.assertEqual(run.causes, [Cause("Started by user ana", "ana")])
        self.assertEqual(run.changes, [Change("abc1234", "Ana Lima", "feat: ship it")])
        self.assertEqual(run.trigger, "Started by user ana")
        self.assertEqual(
            run.started_at, datetime.fromtimestamp(STARTED / 1000, tz=timezone.utc)
        )
        self.assertEqual(run.url, f"{BASE}/job/team/job/app/7/")

    def test_the_revision_of_the_apps_repository_wins_over_the_library(self):
        library = (
            "5128889",
            "refs/remotes/origin/main",
            "https://github.com/acme/devops.git",
        )
        app = ("3936209", "refs/tags/v0.21.1", "https://github.com/acme/mcp.git")

        for order in ([library, app], [app, library]):
            fake = FakeJenkins()
            fake.job("mcp", "blue")
            fake.run("mcp", 45, None, [], [], revisions=order)
            run = JenkinsRunner(http=fake, repo="acme/mcp").run("mcp", 45)

            self.assertEqual((run.sha, run.branch), ("3936209", "tags/v0.21.1"))

    def test_a_ssh_remote_matches_the_repository(self):
        fake = FakeJenkins()
        fake.job("mcp", "blue")
        fake.run(
            "mcp",
            1,
            "SUCCESS",
            [],
            [],
            revisions=[
                ("1", "refs/remotes/origin/main", "https://github.com/acme/devops.git"),
                ("2", "refs/heads/release", "git@github.com:Acme/mcp.git"),
            ],
        )

        run = JenkinsRunner(http=fake, repo="acme/mcp").run("mcp", 1)

        self.assertEqual((run.sha, run.branch), ("2", "release"))

    def test_without_a_matching_remote_the_first_revision_is_kept(self):
        fake = FakeJenkins()
        fake.job("mcp", "blue")
        revisions = [
            ("1", "refs/remotes/origin/main", "https://github.com/acme/devops.git"),
            ("2", "refs/tags/v1", "https://github.com/acme/mcp.git"),
        ]
        fake.run("mcp", 1, "SUCCESS", [], [], revisions=revisions)

        for repo in ("", "acme/other"):
            run = JenkinsRunner(http=fake, repo=repo).run("mcp", 1)

            self.assertEqual((run.sha, run.branch), ("1", "main"))

    def test_the_repository_reaches_the_runner_from_the_factory(self):
        ci = build_ci_runner(
            "jenkins", base_url=BASE, token="t", username="u", repo="acme/mcp"
        )

        self.assertEqual(ci.repo, "acme/mcp")

    def test_a_cause_without_a_user(self):
        self.assertEqual(
            self.ci.run("team/app", 8).causes, [Cause("Started by timer", None)]
        )

    def test_runs_newest_first_within_the_limit(self):
        runs = self.ci.runs("team/app", 1)

        self.assertEqual([(r.number, r.status) for r in runs], [(8, "running")])
        self.assertIn(
            "{0,1}",
            self.fake.last_query.replace("%7B", "{")
            .replace("%7D", "}")
            .replace("%2C", ","),
        )

    def test_a_missing_build_is_a_provider_error(self):
        with self.assertRaisesRegex(ProviderError, "answered 404"):
            self.ci.run("team/app", 99)

    def test_refused_credentials_are_a_provider_error(self):
        self.fake.status = 401

        with self.assertRaisesRegex(ProviderError, "credentials were refused"):
            self.ci.test()

    def test_test_reaches_the_controller(self):
        self.ci.test()

        self.assertEqual(self.fake.calls[-1][1], "api/json")


class Stages(unittest.TestCase):
    def test_the_stages_of_a_run(self):
        stages = JenkinsRunner(http=world()).stages("team/app", 7)

        self.assertEqual([s.id for s in stages], ["6", "12"])
        self.assertIsInstance(stages[0], Stage)
        self.assertEqual(stages[0].duration_ms, 1200)
        self.assertEqual(
            stage_tuples(stages), [("Build", "SUCCESS"), ("Deploy", "SUCCESS")]
        )


class Logs(unittest.TestCase):
    def setUp(self):
        self.ci = JenkinsRunner(http=world())

    def test_the_whole_console_and_where_to_resume(self):
        chunk = self.ci.log("team/app", 7)

        self.assertEqual(chunk.text, "Cloning\nBuilding\nFinished: SUCCESS\n")
        self.assertEqual(chunk.next_start, len(chunk.text.encode()))
        self.assertFalse(chunk.more)

    def test_resuming_from_an_offset(self):
        chunk = self.ci.log("team/app", 7, start=8)

        self.assertEqual(chunk.text, "Building\nFinished: SUCCESS\n")

    def test_a_running_build_has_more(self):
        self.assertTrue(self.ci.log("team/app", 8).more)

    def test_one_stage(self):
        chunk = self.ci.log("team/app", 7, node="12")

        self.assertEqual((chunk.text, chunk.more), ("deployed\n", False))
        self.assertTrue(self.ci.log("team/app", 8, node="6").more)

    def test_an_unknown_node_is_a_provider_error(self):
        with self.assertRaises(ProviderError):
            self.ci.log("team/app", 7, node="99")


class LargeConsole(unittest.TestCase):
    def setUp(self):
        self.fake = world()
        self.lines = [f"step {n:06d} " + "x" * 90 for n in range(60_000)]
        self.fake.run("team/app", 20, "SUCCESS", ["Started by timer"], self.lines)
        self.whole = "".join(f"{line}\n" for line in self.lines)
        self.ci = JenkinsRunner(http=self.fake)

    def test_one_read_stays_within_the_window(self):
        chunk = self.ci.log("team/app", 20, limit=65536)

        self.assertLessEqual(self.fake.read, 65537)
        self.assertLessEqual(len(chunk.text.encode()), 65536)
        self.assertTrue(chunk.text.endswith("\n"))
        self.assertTrue(chunk.more)
        self.assertEqual(chunk.next_start, len(chunk.text.encode()))

    def test_the_default_window_bounds_a_read(self):
        chunk = self.ci.log("team/app", 20)

        self.assertLessEqual(len(chunk.text.encode()), LOG_WINDOW)
        self.assertGreater(len(self.whole), 20 * LOG_WINDOW)

    def test_the_stream_gives_back_the_whole_console_window_by_window(self):
        reads = []
        text = []

        for chunk in self.ci.log_stream("team/app", 20, limit=262144):
            reads.append(len(chunk.text.encode()))
            text.append(chunk.text)

        self.assertEqual("".join(text), self.whole)
        self.assertLessEqual(max(reads), 262144)
        self.assertGreater(len(reads), 20)
        self.assertTrue(all(t.endswith("\n") for t in text))

    def test_the_last_window_says_nothing_more(self):
        start = len(self.whole.encode()) - 100
        chunk = self.ci.log("team/app", 20, start=start, limit=4096)

        self.assertEqual(chunk.next_start, len(self.whole.encode()))
        self.assertFalse(chunk.more)

    def test_a_window_never_splits_a_character(self):
        self.fake.run("team/app", 21, "SUCCESS", [], ["ação" * 5000])
        data = ("ação" * 5000 + "\n").encode()
        start, text = 0, []

        while True:
            chunk = self.ci.log("team/app", 21, start=start, limit=1001)
            text.append(chunk.text)

            if not chunk.more:
                break

            start = chunk.next_start

        self.assertEqual("".join(text).encode(), data)

    def test_a_running_build_has_more_once_caught_up(self):
        self.fake.run("team/app", 22, None, [], ["a", "b"])
        chunk = self.ci.log("team/app", 22, start=4)

        self.assertEqual((chunk.text, chunk.next_start, chunk.more), ("", 4, True))

    def test_the_console_size_is_read_without_reading_the_console(self):
        self.fake.run("team/app", 23, None, [], ["a" * 99] * 500)

        before = self.fake.read
        size = self.ci.log_size("team/app", 23)

        self.assertEqual(size, 100 * 500)
        self.assertLessEqual(self.fake.read - before, 2)

    def test_a_stage_size_is_its_log_length(self):
        self.fake.stage("team/app", 20, "31", "Small", "SUCCESS", log="12345\n")

        self.assertEqual(self.ci.log_size("team/app", 20, "31"), 6)

    def test_a_stage_log_is_windowed_too(self):
        self.fake.stage("team/app", 20, "30", "Big", "SUCCESS", log="line\n" * 1000)

        first = self.ci.log("team/app", 20, node="30", limit=100)
        rest = list(self.ci.log_stream("team/app", 20, first.next_start, "30", 100))

        self.assertEqual(len(first.text), 100)
        self.assertTrue(first.more)
        self.assertEqual(first.text + "".join(c.text for c in rest), "line\n" * 1000)


class Reports(unittest.TestCase):
    def setUp(self):
        self.fake = world()
        self.ci = JenkinsRunner(http=self.fake)

    def test_no_report_is_none(self):
        self.assertIsNone(self.ci.tests("team/app", 7))

    def test_totals_and_failures(self):
        self.fake.report(
            "team/app",
            7,
            passed=10,
            skipped=2,
            failures=[
                {
                    "className": "app.tests.Pay",
                    "name": "test_refund",
                    "errorDetails": "expected 1",
                    "errorStackTrace": "Traceback ...",
                }
            ],
        )

        report = self.ci.tests("team/app", 7)

        self.assertEqual(
            (report.total, report.failed, report.skipped, report.passed),
            (13, 1, 2, 10),
        )
        self.assertEqual(
            (report.failures[0].class_name, report.failures[0].message),
            ("app.tests.Pay", "expected 1"),
        )

    def test_artifacts_and_their_content(self):
        self.fake.archive("team/app", 7, "dist/app.whl", b"x" * 70000)

        self.assertEqual(
            [a.path for a in self.ci.artifacts("team/app", 7)], ["dist/app.whl"]
        )
        self.assertEqual(
            b"".join(self.ci.artifact("team/app", 7, "dist/app.whl")), b"x" * 70000
        )

    def test_artifact_paths_cannot_climb(self):
        with self.assertRaises(ProviderError):
            list(self.ci.artifact("team/app", 7, "../secrets"))

    def test_pending_inputs(self):
        self.fake.ask("team/app", 8, "Approve", "Deploy to prod?")

        [question] = self.ci.pending_inputs("team/app", 8)

        self.assertEqual(
            (question.id, question.message), ("Approve", "Deploy to prod?")
        )


class QueueAndExecutors(unittest.TestCase):
    def test_what_waits(self):
        fake = world()
        fake.queued = [
            {
                "id": 41,
                "why": "Waiting for next available executor",
                "inQueueSince": 1795502400000,
                "task": {"_class": "x", "name": "app", "fullName": "team/app"},
            }
        ]

        [item] = JenkinsRunner(http=fake).queue()

        self.assertEqual(
            (item.job, item.why), ("team/app", "Waiting for next available executor")
        )
        self.assertEqual(item.since.year, 2026)

    def test_executors_say_what_they_run(self):
        fake = world()
        fake.computers = [
            {
                "_class": "hudson.model.Hudson$MasterComputer",
                "displayName": "Built-In Node",
                "executors": [
                    {
                        "_class": "hudson.model.Executor",
                        "idle": False,
                        "currentExecutable": {
                            "_class": "org.jenkinsci.plugins.workflow.job.WorkflowRun",
                            "number": 8,
                            "url": f"{BASE}/job/team/job/app/8/",
                        },
                    },
                    {
                        "_class": "hudson.model.Executor",
                        "idle": True,
                        "currentExecutable": None,
                    },
                ],
                "oneOffExecutors": [],
            }
        ]

        busy, idle = JenkinsRunner(http=fake).executors()

        self.assertEqual(
            (busy.node, busy.busy, busy.job, busy.number),
            ("Built-In Node", True, "team/app", 8),
        )
        self.assertEqual((idle.busy, idle.job), (False, None))


class Starting(unittest.TestCase):
    def setUp(self):
        self.fake = world()
        self.ci = JenkinsRunner(http=self.fake)

    def test_a_build_is_queued_with_its_parameters_and_the_crumb(self):
        ref = self.ci.start("team/app", "", {"RELEASE_TAG": "v1.2.0"})

        posted = [c for c in self.fake.calls if c[0] == "POST"]
        self.assertEqual(posted[0][1], "job/team/job/app/buildWithParameters")
        self.assertEqual(ref.id, "queue:100")
        self.assertEqual(self.fake.waiting[100]["params"], {"RELEASE_TAG": "v1.2.0"})

    def test_the_queue_item_becomes_the_build(self):
        ref = self.ci.start("team/app", "main")

        self.assertIsNone(self.ci.run_of("team/app", ref))

        self.fake.leave(100, "team/app", 8)

        self.assertEqual(self.ci.run_of("team/app", ref).number, 8)

    def test_a_cancelled_item_is_a_deploy_error(self):
        ref = self.ci.start("team/app", "main")
        self.fake.cancel(100)

        with self.assertRaisesRegex(DeployError, "cancelled"):
            self.ci.run_of("team/app", ref)

    def test_a_ref_without_a_queue_item_is_looked_up_among_runs(self):
        with self.assertRaises(NotImplementedError):
            self.ci.run_of("team/app", RunRef(id="team/app@main"))


class ThroughTheCore(unittest.TestCase):
    def test_the_core_builds_this_runner_from_the_entry_point(self):
        runner = build_ci_runner(
            "jenkins", base_url="https://jenkins.example.com", username="ana", token="t"
        )

        self.assertIsInstance(runner, JenkinsRunner)
        self.assertTrue(runner.http.headers["authorization"].startswith("Basic "))

    def test_a_dispatched_target_deploys_through_this_runner(self):
        fake = world()
        config = Config.from_dict(
            {
                "project": {"name": "app"},
                "deploy": {
                    "targets": [
                        {
                            "name": "prod",
                            "kind": "acme/cluster",
                            "run_by": "jenkins",
                            "observe": False,
                            "job": "team/app",
                            "version_parameter": "RELEASE_TAG",
                        }
                    ]
                },
            }
        )
        config.ci = [JenkinsRunner(http=fake)]
        [target] = config.dispatched()
        original = fake.queue_build

        def queue_and_run(route, q):
            res = original(route, q)
            fake.run(
                "team/app", 9, "SUCCESS", ["Started by user ana"], ["ok"], params=q
            )
            fake.leave(100, "team/app", 9)
            return res

        fake.queue_build = queue_and_run

        with (
            TemporaryDirectory() as tmp,
            mock.patch("action_platform.providers.deploy.dispatched.POLL_SECONDS", 0),
        ):
            target.preflight(
                Context(
                    repo_root=Path(tmp),
                    next_version="1.2.0",
                    stage="prod",
                    tag="v1.2.0",
                )
            )
            result = target.deploy(
                Context(
                    repo_root=Path(tmp),
                    next_version="1.2.0",
                    stage="prod",
                    tag="v1.2.0",
                )
            )

        self.assertTrue(result.ok, result.error)
        self.assertEqual(result.url, f"{BASE}/job/team/job/app/9/")
        self.assertEqual(fake.waiting[100]["executable"]["number"], 9)

    def test_without_the_version_parameter_the_deploy_is_refused(self):
        config = Config.from_dict(
            {
                "deploy": {
                    "targets": [
                        {
                            "name": "prod",
                            "kind": "pypi",
                            "package": "app",
                            "run_by": "jenkins",
                            "observe": False,
                            "job": "team/app",
                        }
                    ]
                }
            }
        )
        config.ci = [JenkinsRunner(http=world())]

        with (
            TemporaryDirectory() as tmp,
            self.assertRaisesRegex(DeployError, "version_parameter"),
        ):
            config.dispatched()[0].preflight(
                Context(repo_root=Path(tmp), next_version="1.0.0", stage="prod")
            )
