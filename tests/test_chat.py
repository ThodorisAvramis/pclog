import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from pclog import chat, db, pclog


def say(text):
    return [{"message": {"content": part}} for part in text]


def call(name, **arguments):
    return [{"message": {"content": "", "tool_calls": [
        {"function": {"name": name, "arguments": arguments}}
    ]}}]


class FakeOllama(BaseHTTPRequestHandler):
    """Plays back scripted replies in the same streaming format as Ollama."""

    def do_GET(self):
        self.reply([{"models": [{"name": chat.DEFAULT_MODEL}]}])

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "num_predict" in body["options"]:  # warm-up
            return self.reply([{"message": {"content": "x"}}])
        self.server.requests.append(body)
        self.reply(self.server.replies.pop(0))

    def reply(self, chunks):
        self.send_response(200)
        self.end_headers()
        for chunk in chunks:
            self.wfile.write(json.dumps(chunk).encode() + b"\n")

    def log_message(self, *args):
        pass


class ChatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = HTTPServer(("127.0.0.1", 0), FakeOllama)
        self.server.replies, self.server.requests = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f"http://127.0.0.1:{self.server.server_port}"
        for patcher in (
            mock.patch.object(db, "DB_PATH", Path(tmp.name) / "jobs.db"),
            mock.patch.object(chat, "OLLAMA_URL", url),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        db.init_db()

    def chat(self, typed, replies, *argv):
        """Run a chat session. Returns (exit code, stdout, stderr)."""
        self.server.replies[:] = replies
        out, err, code = io.StringIO(), io.StringIO(), 0
        with (
            mock.patch("builtins.input", side_effect=[*typed, EOFError]),
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):
            try:
                pclog.main(["chat", *argv])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_add_after_confirmation(self):
        self.chat(["dell, no post", "y"], [call("add_job", device="Dell", issue="No POST", notes=" ")])
        job = db.get_job(1)
        self.assertEqual((job["device"], job["issue"], job["notes"]), ("Dell", "No POST", None))

    def test_nothing_saved_without_a_yes(self):
        for answer in ("n", ""):
            self.chat(["dell", answer], [call("add_job", device="Dell", issue="No POST")])
        self.assertEqual(db.list_jobs(show_all=True), [])

    def test_missing_issue_is_asked_for(self):
        self.chat(["canon came in", ""], [call("add_job", device="Canon")])
        self.assertEqual(db.list_jobs(show_all=True), [])
        self.chat(["canon came in", "Streaks", "y"], [call("add_job", device="Canon")])
        self.assertEqual(db.get_job(1)["issue"], "Streaks")

    def test_missing_device_is_asked_by_the_model(self):
        _, out, _ = self.chat(["it is dead"], [call("add_job", issue="Dead"), say(["Which ", "device?"])])
        self.assertIn("Which device?", out)
        self.assertEqual(db.list_jobs(show_all=True), [])

    def test_lookup_then_resolve(self):
        db.add_job("Canon", "Streaks", "Has refill ink")
        db.add_job("Dell", "No POST")
        self.chat(["canon is done, new cartridge", "yes"], [
            call("list_jobs", search="canon"),
            call("resolve_job", id="1", notes="New cartridge"),
        ])
        self.assertEqual(db.get_job(1)["status"], "resolved")
        self.assertEqual(db.get_job(1)["notes"], "Has refill ink\nResolution: New cartridge")
        self.assertEqual(db.get_job(2)["status"], "open")
        sent = self.server.requests[1]["messages"][-1]
        self.assertEqual((sent["role"], sent["tool_name"]), ("tool", "list_jobs"))
        self.assertEqual(json.loads(sent["content"])["count"], 1)

    def test_bad_tool_calls_are_reported_to_the_model(self):
        for name, args in [
            ("delete_job", {}), ("view_job", {"id": "x"}), ("view_job", {"id": 99}),
            ("view_job", {"id": 10**30}), ("resolve_job", None),
        ]:
            with self.subTest(name=name, args=args):
                self.assertTrue(chat.run_tool(name, args)[0].startswith("Error"))

    def test_delete_request_changes_nothing(self):
        db.add_job("Dell", "No POST")
        _, out, _ = self.chat(["delete job 1"], [call("not_supported")])
        self.assertIn("can't delete", out)
        self.assertEqual(len(db.list_jobs(show_all=True)), 1)

    def test_endless_tool_calls_stop(self):
        _, out, _ = self.chat(["hi"], [call("list_jobs")] * chat.MAX_MODEL_CALLS)
        self.assertIn("too many steps", out)

    def test_ollama_error_keeps_chat_alive(self):
        code, out, err = self.chat(["hi", "again"], [[{"error": "out of memory"}], say(["Hello"])])
        self.assertEqual(code, 0)
        self.assertIn("out of memory", err)
        self.assertIn("Hello", out)
        self.assertEqual(len(self.server.requests[1]["messages"]), 2)

    def test_missing_model(self):
        code, _, err = self.chat([], [], "--model", "nope")
        self.assertEqual(code, 1)
        self.assertIn("ollama pull nope", err)

    def test_ollama_not_running(self):
        with mock.patch.object(chat, "OLLAMA_URL", "http://127.0.0.1:1"):
            code, _, err = self.chat([], [])
        self.assertEqual(code, 1)
        self.assertIn("Can't reach Ollama", err)

    def test_trim_keeps_system_prompt_and_whole_turns(self):
        messages = [{"role": "system"}]
        for _ in range(30):
            messages += [{"role": "user"}, {"role": "assistant"}, {"role": "tool"}]
        chat.trim_history(messages)
        self.assertLessEqual(len(messages), chat.MAX_HISTORY)
        self.assertEqual([m["role"] for m in messages[:2]], ["system", "user"])


if __name__ == "__main__":
    unittest.main()
