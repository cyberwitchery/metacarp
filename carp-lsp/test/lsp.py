#!/usr/bin/env python3
"""Exercise the language server through its protocol, as an editor would."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest


BINARY = str(Path(sys.argv.pop(1)).resolve())
CORE = str(Path(sys.argv.pop(1)).resolve())


class Server:
    """A running `metacarp lsp` and the messages it has sent."""

    def __init__(self, cwd):
        environment = dict(os.environ, CARP_DIR=str(Path(CORE).parent))
        self.process = subprocess.Popen(
            [BINARY, "lsp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=environment, cwd=cwd,
        )
        self.messages = queue.Queue()
        self.shown = {}
        self.garbage = []
        self.next_id = 0
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self.process.stderr.read, daemon=True).start()

    def _read(self):
        out = self.process.stdout
        while True:
            length = None
            while True:
                line = out.readline()
                if not line:
                    return
                if line in (b"\r\n", b"\n"):
                    break
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
                else:
                    self.garbage.append(line)
            if length is None:
                self.garbage.append(b"<header without a length>")
                return
            message = json.loads(out.read(length))
            if message.get("method") == "textDocument/publishDiagnostics":
                self.shown[message["params"]["uri"]] = message["params"]["diagnostics"]
            self.messages.put(message)

    def send(self, message):
        body = json.dumps(dict(jsonrpc="2.0", **message)).encode()
        self.process.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self.process.stdin.flush()

    def notify(self, method, params=None):
        self.send({"method": method, "params": params})

    def request(self, method, params=None, timeout=30):
        self.next_id += 1
        self.send({"id": self.next_id, "method": method, "params": params})
        return self.wait(lambda m: m.get("id") == self.next_id, timeout)

    def wait(self, wanted, timeout=60):
        """Returns the next message `wanted` accepts, dropping the others."""
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError("no such message within %ss" % timeout)
            try:
                message = self.messages.get(timeout=remaining)
            except queue.Empty:
                continue
            if wanted(message):
                return message

    def diagnostics(self, uri, wanted=lambda found: True, timeout=60):
        """Returns the next diagnostics published for `uri` that `wanted` accepts."""
        message = self.wait(
            lambda m: m.get("method") == "textDocument/publishDiagnostics"
            and m["params"]["uri"] == uri and wanted(m["params"]["diagnostics"]),
            timeout,
        )
        return message["params"]["diagnostics"]

    def settled(self, uri):
        """Returns the diagnostics that `uri` shows once the server has
        checked everything sent so far, which it does before it answers a
        hover."""
        self.request("textDocument/hover", {
            "textDocument": {"uri": uri}, "position": {"line": 0, "character": 0},
        }, timeout=120)
        return self.shown.get(uri)

    def open(self, path, text=None):
        if text is None:
            text = Path(path).read_text()
        self.notify("textDocument/didOpen", {
            "textDocument": {"uri": uri(path), "languageId": "carp", "version": 1, "text": text},
        })

    def change(self, path, text):
        self.notify("textDocument/didChange", {
            "textDocument": {"uri": uri(path), "version": 2},
            "contentChanges": [{"text": text}],
        })

    def hover(self, path, text, needle, inside=1):
        """Returns the text shown over the first `needle` of `text`, or the
        empty string."""
        answer = self.request("textDocument/hover", {
            "textDocument": {"uri": uri(path)}, "position": position(text, needle, inside),
        }, timeout=120)
        result = answer.get("result")
        return "" if result is None else result["contents"]["value"]

    def complete(self, path, text, needle):
        """Returns the completions at the end of the first `needle` of `text`,
        by label."""
        answer = self.request("textDocument/completion", {
            "textDocument": {"uri": uri(path)}, "position": position(text, needle, len(needle)),
        }, timeout=120)
        result = answer.get("result") or []
        items = result["items"] if isinstance(result, dict) else result
        return {item["label"]: item for item in items}

    def at(self, method, path, text, needle, inside=1, **more):
        """Returns the result of the request `method` at the first `needle`
        of `text`."""
        params = {"textDocument": {"uri": uri(path)}, "position": position(text, needle, inside)}
        params.update(more)
        return self.request(method, params, timeout=120).get("result")

    def held_kilobytes(self):
        """Returns the memory the server holds.

        On macos that is the physical footprint. The resident size there also
        counts pages the allocator has freed and keeps for reuse, so it rises
        for a while under a constant load.
        """
        pid = str(self.process.pid)
        if sys.platform == "darwin":
            shown = subprocess.run(["top", "-l", "1", "-pid", pid, "-stats", "mem"],
                                   capture_output=True, text=True, check=True)
            value = shown.stdout.split()[-1].rstrip("+-")
            return int(float(value[:-1]) * {"K": 1, "M": 1024, "G": 1024 * 1024}[value[-1]])
        shown = subprocess.run(["ps", "-o", "rss=", "-p", pid],
                               capture_output=True, text=True, check=True)
        return int(shown.stdout.strip())

    def stop(self):
        try:
            self.request("shutdown")
            self.notify("exit")
            self.process.stdin.close()
            return self.process.wait(timeout=30)
        except Exception:
            self.process.kill()
            raise


def uri(path):
    return Path(path).as_uri()


def position(text, needle, inside=0):
    """Returns the protocol position `inside` characters into the first
    `needle` of `text`."""
    before = text[:text.index(needle) + inside]
    line = before.count("\n")
    column = before[before.rfind("\n") + 1:]
    return {"line": line, "character": len(column.encode("utf-16-le")) // 2}


def text_at(text, found):
    """Returns the text of `text` that the protocol range `found` covers, for a
    range on one line of plain characters."""
    line = text.split("\n")[found["start"]["line"]]
    return line[found["start"]["character"]:found["end"]["character"]]


def has_error(found):
    return len(found) > 0


def is_clean(found):
    return found == []


LIBRARY = "(defmodule Lib\n  (defn twice [x] (Int.+ x x)))\n"
PROGRAM = '(load "lib.carp")\n\n(defn main []\n  (IO.println &(str (Lib.twice 2))))\n'


LOOP = ("(defn- total [xs]\n  (let-do [sum 0]\n    (for [i 0 (Array.length xs)]\n"
        "      (set! sum (+ sum @(Array.unsafe-nth xs i))))\n    sum))\n")


SHAPES = (
    "(deftype Point [x Int y Int])\n"
    "(deftype Shape\n  (Circle [Int])\n  Dot)\n"
    "(defmodule Point\n  (defn sum [p] (Int.+ @(Point.x p) @(Point.y p))))\n"
    "(sig origin (Fn [] Point))\n"
    "(defn origin [] (Point.init 0 0))\n"
    "(defn area [s]\n  (match-ref s\n    (Shape.Circle r) @r\n    (Shape.Dot) 0))\n"
    "(defn main []\n  (let [p (Point.set-x (origin) 3)\n        s (Shape.Circle 2)]\n"
    "    (IO.println &(str (Int.+ (Point.sum &p) (area &s))))))\n"
)


TOOLS = (
    "(defmodule Tools\n  (defndynamic wrap [form] (list 'Int.inc form))\n"
    "  (defmacro bump [form] (wrap form)))\n"
    "(defmacro twice [form] (list 'do form form))\n"
    "(defn main []\n  (twice (IO.println &(str (Tools.bump 1)))))\n"
)


def written(text, found):
    """Returns the line and the text of each of the protocol ranges or edits
    `found` in `text`, in order."""
    ranges = [item.get("range", item) for item in found]
    return sorted((item["start"]["line"], text_at(text, item)) for item in ranges)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        # the server follows symbolic links, and so does the test
        self.root = Path(self.directory.name).resolve() / "project"
        (self.root / ".git").mkdir(parents=True)
        self.write("project.carp", PROGRAM)
        self.write("lib.carp", LIBRARY)
        self.server = None

    def tearDown(self):
        if self.server is not None:
            process = self.server.process
            if process.poll() is None:
                process.kill()
            process.wait()
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
        self.directory.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def start(self):
        self.server = Server(str(self.root))
        return self.server.request("initialize", {"rootUri": uri(self.root), "capabilities": {}})

    def test_initialize_announces_whole_text_sync_and_utf16(self):
        answer = self.start()
        capabilities = answer["result"]["capabilities"]
        self.assertEqual(capabilities["positionEncoding"], "utf-16")
        self.assertEqual(capabilities["textDocumentSync"]["change"], 1)
        self.assertTrue(capabilities["textDocumentSync"]["openClose"])
        self.assertEqual(answer["result"]["serverInfo"]["name"], "metacarp")

    def test_shutdown_then_exit_ends_with_zero(self):
        self.start()
        self.assertEqual(self.server.stop(), 0)

    def test_exit_without_shutdown_ends_with_one(self):
        self.start()
        self.server.notify("exit")
        self.assertEqual(self.server.process.wait(timeout=30), 1)

    def test_an_unknown_request_is_refused(self):
        self.start()
        answer = self.server.request("textDocument/noSuchThing", {})
        self.assertEqual(answer["error"]["code"], -32601)

    def test_a_request_before_initialize_is_refused(self):
        self.server = Server(str(self.root))
        hover = {"textDocument": {"uri": uri(self.root / "lib.carp")},
                 "position": {"line": 0, "character": 0}}
        answer = self.server.request("textDocument/hover", hover, timeout=120)
        self.assertEqual(answer["error"]["code"], -32002)
        self.server.open(self.root / "lib.carp")
        answer = self.server.request("initialize", {"rootUri": uri(self.root), "capabilities": {}})
        self.assertIn("capabilities", answer["result"])
        self.assertEqual(self.server.shown, {})

    def test_a_request_after_shutdown_is_refused(self):
        self.start()
        self.server.request("shutdown")
        hover = {"textDocument": {"uri": uri(self.root / "lib.carp")},
                 "position": {"line": 0, "character": 0}}
        self.assertEqual(self.server.request("textDocument/hover", hover)["error"]["code"], -32600)
        self.server.notify("exit")
        self.assertEqual(self.server.process.wait(timeout=30), 0)

    def test_a_valid_file_has_no_diagnostics(self):
        self.start()
        self.server.open(self.root / "lib.carp")
        self.assertEqual(self.server.diagnostics(uri(self.root / "lib.carp")), [])

    def test_a_type_error_in_an_unsaved_buffer_is_located_in_utf16(self):
        self.start()
        path = self.root / "lib.carp"
        self.server.open(path)
        self.server.diagnostics(uri(path))
        # the file on disk stays valid; only the buffer is wrong
        self.server.change(path, '(defmodule Lib\n  (defn twice [x] (Int.+ x "ä𝄞" x)))\n')
        found = self.server.diagnostics(uri(path), has_error)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["severity"], 1)
        self.assertIn("infer", found[0]["message"])
        self.assertIn("Int.+", found[0]["message"])
        # `ä` is one utf-16 code unit and `𝄞` is two
        self.assertEqual(found[0]["range"], {
            "start": {"line": 1, "character": 18},
            "end": {"line": 1, "character": 35},
        })
        self.assertEqual(path.read_text(), LIBRARY)

    def test_a_parse_error_is_located(self):
        self.start()
        path = self.root / "lib.carp"
        self.server.open(path, "(defmodule Lib\n  (defn twice [x] (Int.+ x x))\n")
        found = self.server.diagnostics(uri(path), has_error)
        self.assertIn("parse error", found[0]["message"])
        self.assertEqual(found[0]["range"]["start"], {"line": 2, "character": 0})

    def test_an_edit_shows_the_error_it_causes_in_another_file(self):
        self.start()
        library = self.root / "lib.carp"
        program = self.root / "project.carp"
        self.server.open(library)
        self.server.diagnostics(uri(library))
        self.server.change(library, "(defmodule Lib\n  (defn twice [x] (String.length x)))\n")
        found = self.server.diagnostics(uri(program), has_error)
        self.assertIn("Lib.twice", found[0]["message"])
        self.assertEqual(found[0]["range"]["start"]["line"], 3)
        self.server.change(library, LIBRARY)
        self.assertEqual(self.server.diagnostics(uri(program), is_clean), [])

    def test_an_ownership_error_is_reported(self):
        self.start()
        path = self.write("project.carp",
                          "(defn main []\n  (let-do [data @\"DATA\"\n           r &data]\n"
                          "    (delete data)\n    (IO.println r)))\n")
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertIn("ownership", found[0]["message"])
        self.assertIn("`data`", found[0]["message"])
        self.assertEqual(found[0]["range"]["start"]["line"], 4)

    def test_the_entry_is_named_after_the_origin_remote(self):
        (self.root / ".git").rmdir()
        for command in (["init", "-q"],
                        ["remote", "add", "origin", "git@github.com:someone/thing.carp.git"]):
            subprocess.run(["git", "-C", str(self.root)] + command, check=True)
        self.write("thing.carp", '(load "lib.carp")\n(defn broken [] (Lib.twice "no"))\n')
        self.start()
        self.server.open(self.root / "lib.carp")
        found = self.server.diagnostics(uri(self.root / "thing.carp"), has_error)
        self.assertIn("Lib.twice", found[0]["message"])

    def test_main_is_the_entry_when_no_file_has_the_repository_name(self):
        (self.root / "project.carp").unlink()
        self.write("main.carp", '(load "lib.carp")\n(defn broken [] (Lib.twice "no"))\n')
        self.start()
        self.server.open(self.root / "lib.carp")
        found = self.server.diagnostics(uri(self.root / "main.carp"), has_error)
        self.assertIn("Lib.twice", found[0]["message"])

    def test_a_file_the_entry_does_not_load_is_checked_on_its_own(self):
        path = self.write("test/lib.carp", '(load "../lib.carp")\n(defn broken [] (Lib.twice "no"))\n')
        self.start()
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertIn("Lib.twice", found[0]["message"])

    def test_a_file_another_open_file_loads_is_checked_there(self):
        (self.root / "project.carp").unlink()
        part_text = "(defn shout [] (IO.println &(greeting)))\n"
        part = self.write("part.carp", part_text)
        whole = self.write("whole.carp",
                           '(defn greeting [] @"hi")\n(load "part.carp")\n(defn start [] (shout))\n')
        self.start()
        self.server.open(part)
        self.assertIn("greeting", self.server.settled(uri(part))[0]["message"])
        self.server.open(whole)
        self.assertEqual(self.server.settled(uri(part)), [])
        self.server.change(part, part_text + "\n")
        self.assertEqual(self.server.settled(uri(part)), [])
        self.server.notify("textDocument/didClose", {"textDocument": {"uri": uri(whole)}})
        self.assertIn("greeting", self.server.settled(uri(part))[0]["message"])

    def test_an_edit_reaches_every_program_that_loads_the_file(self):
        halves = "(defmodule Lib\n  (defn halve [x] (Int./ x 2)))\n"
        self.write("lib.carp", halves)
        self.write("project.carp", '(load "lib.carp")\n(defn main [] (IO.println &(str (Lib.halve 2))))\n')
        check = self.write("test/check.carp", '(load "lib.carp")\n(defn check [] (Lib.halve 3))\n')
        lib = self.root / "lib.carp"
        self.start()
        self.server.open(check)
        self.server.open(lib)
        self.assertEqual(self.server.settled(uri(check)), [])
        self.server.change(lib, halves.replace("halve", "split"))
        self.assertIn("Lib.halve", self.server.settled(uri(check))[0]["message"])
        self.assertIn("Lib.halve", self.server.shown[uri(self.root / "project.carp")][0]["message"])
        self.server.change(lib, halves)
        self.assertEqual(self.server.settled(uri(check)), [])
        self.assertEqual(self.server.shown[uri(self.root / "project.carp")], [])

    def test_closing_the_last_file_of_a_program_clears_what_it_showed(self):
        self.write("lib.carp", LIBRARY.replace("x x", 'x "no"'))
        self.start()
        path = self.root / "project.carp"
        self.server.open(path)
        self.server.settled(uri(path))
        self.assertTrue(has_error(self.server.shown[uri(self.root / "lib.carp")]))
        self.server.notify("textDocument/didClose", {"textDocument": {"uri": uri(path)}})
        self.server.settled(uri(path))
        self.assertEqual(self.server.shown[uri(self.root / "lib.carp")], [])

    def test_every_error_of_a_file_is_reported(self):
        self.start()
        path = self.write("project.carp",
                          '(defn one [] (Int.+ 1 "one"))\n'
                          "(defn two [] (no-such-name 2))\n"
                          "(defn three [] (String.length 3))\n")
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertEqual(sorted(d["range"]["start"]["line"] for d in found), [0, 1, 2])
        self.assertIn("no-such-name", " ".join(d["message"] for d in found))

    def test_errors_in_two_files_are_reported_together(self):
        self.start()
        library = self.root / "lib.carp"
        program = self.root / "project.carp"
        self.server.open(program, PROGRAM + "(defn other [] (String.length 3))\n")
        self.server.diagnostics(uri(program), has_error)
        self.server.open(library, LIBRARY + '(defn bad [] (Int.+ 1 "no"))\n')
        in_library = self.server.settled(uri(library))
        in_program = self.server.settled(uri(program))
        self.assertEqual([d["range"]["start"]["line"] for d in in_library], [2])
        self.assertEqual([d["range"]["start"]["line"] for d in in_program], [4])

    def test_broken_syntax_does_not_hide_other_errors(self):
        self.start()
        path = self.write("project.carp",
                          '(defn one [] (Int.+ 1 "one"))\n'
                          "(defn two [x] (Int.+ x 1)\n")
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        phases = sorted(d["message"].split(":")[0] for d in found)
        self.assertEqual(phases, ["infer", "parse"])

    def test_every_ownership_error_is_reported(self):
        self.start()
        path = self.write("project.carp",
                          "(defn one []\n  (let-do [data @\"DATA\"\n           r &data]\n"
                          "    (delete data)\n    (IO.println r)))\n"
                          "(defn two []\n  (let-do [text @\"TEXT\"\n           r &text]\n"
                          "    (delete text)\n    (IO.println r)))\n")
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertEqual(sorted(d["range"]["start"]["line"] for d in found), [4, 9])
        self.assertTrue(all("ownership" in d["message"] for d in found))

    def test_a_broken_type_does_not_hide_other_errors(self):
        self.start()
        path = self.write("project.carp",
                          "(deftype Bad [x 3])\n"
                          "(deftype Loop [x Loop])\n"
                          '(defn one [] (Int.+ 1 "one"))\n')
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertEqual(sorted(d["range"]["start"]["line"] for d in found), [0, 1, 2])
        phases = sorted(d["message"].split(":")[0] for d in found)
        self.assertEqual(phases, ["infer", "resolve", "validate"])

    def test_an_error_in_a_type_follows_the_type_when_it_moves(self):
        self.start()
        text = ("(deftype Bad [x 3])\n"
                "(deftype Loop [x Loop])\n"
                "(defn one [] 1)\n")
        path = self.write("project.carp", text)
        self.server.open(path)
        lines = lambda found: sorted(d["range"]["start"]["line"] for d in found)
        self.server.diagnostics(uri(path), lambda found: lines(found) == [0, 1])
        self.server.change(path, "\n\n" + text)
        self.server.diagnostics(uri(path), lambda found: lines(found) == [2, 3])
        self.server.change(path, "\n\n" + text.replace("1)", "2)"))
        self.assertEqual(lines(self.server.settled(uri(path))), [2, 3])

    def test_every_missing_implementation_is_reported(self):
        self.start()
        path = self.write("project.carp",
                          "(definterface blurgh (Fn [a] Bool))\n"
                          '(defn one [] (blurgh "x"))\n'
                          "(defn two [] (blurgh 1))\n")
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertEqual(sorted(d["range"]["start"]["line"] for d in found), [1, 2])
        self.assertTrue(all("no implementation" in d["message"] for d in found))

    def test_a_load_that_names_no_file_is_reported_at_the_load(self):
        self.start()
        path = self.write("project.carp", '(defn main [] 1)\n(load "nowhere.carp")\n')
        self.server.open(path)
        found = self.server.diagnostics(uri(path), has_error)
        self.assertEqual(len(found), 1)
        self.assertIn("nowhere.carp", found[0]["message"])
        self.assertEqual(found[0]["range"]["start"]["line"], 1)

    def test_hover_shows_the_type_of_a_function_of_another_file(self):
        answer = self.start()
        self.assertTrue(answer["result"]["capabilities"].get("hoverProvider"))
        path = self.root / "project.carp"
        self.server.open(path)
        shown = self.server.hover(path, PROGRAM, "Lib.twice", 5)
        self.assertIn("Lib.twice", shown)
        self.assertIn("(Fn [Int] Int)", shown)
        self.assertIn("Lib : module", self.server.hover(path, PROGRAM, "Lib.twice"))

    def test_hover_shows_the_type_of_a_local(self):
        self.start()
        text = '(load "lib.carp")\n(defn main []\n  (let [number (Lib.twice 2)]\n    (IO.println &(str number))))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        self.assertIn("number : Int", self.server.hover(path, text, "number))"))

    def test_hover_shows_the_type_of_a_core_function(self):
        self.start()
        path = self.root / "project.carp"
        self.server.open(path)
        shown = self.server.hover(path, PROGRAM, "IO.println", 4)
        self.assertIn("IO.println", shown)
        self.assertIn("String", shown)

    def test_hover_beside_a_name_shows_nothing(self):
        self.start()
        path = self.root / "project.carp"
        self.server.open(path)
        self.server.diagnostics(uri(path))
        self.assertEqual(self.server.hover(path, PROGRAM, "\n\n(defn"), "")
        self.assertNotEqual(self.server.hover(path, PROGRAM, "Lib.twice"), "")

    def test_hover_in_a_macro_call_shows_only_what_is_written(self):
        self.start()
        path = self.write("project.carp", LOOP)
        self.server.open(path)
        self.assertEqual(self.server.hover(path, LOOP, "0 (Array", 0), "")
        self.assertEqual(self.server.hover(path, LOOP, "(for", 0), "")
        self.assertIn("for : macro", self.server.hover(path, LOOP, "for [i"))
        self.assertIn("xs : (Ref (Array Int))", self.server.hover(path, LOOP, "xs)]"))
        self.assertIsNone(self.server.at("textDocument/definition", path, LOOP, "0 (Array", 0))

    def test_hover_follows_the_unsaved_text(self):
        self.start()
        path = self.root / "lib.carp"
        self.server.open(path)
        text = "(defmodule Lib\n  (defn twice [x] (String.length x)))\n"
        self.server.change(path, text)
        self.assertIn("String", self.server.hover(path, text, "twice"))

    def test_hover_shows_types_beside_an_error(self):
        self.start()
        text = '(defn good [x] (Int.+ x 1))\n(defn bad [] (Int.+ 1 "no"))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        self.assertIn("(Fn [Int] Int)", self.server.hover(path, text, "good"))

    def test_completion_offers_the_functions_of_a_module_of_another_file(self):
        answer = self.start()
        self.assertIn("completionProvider", answer["result"]["capabilities"])
        text = '(load "lib.carp")\n\n(defn main []\n  (IO.println &(str (Lib.tw 2))))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        offered = self.server.complete(path, text, "Lib.tw")
        self.assertIn("Lib.twice", offered)
        self.assertIn("(Fn [Int] Int)", offered["Lib.twice"]["detail"])

    def test_completion_works_in_an_unfinished_form(self):
        self.start()
        text = '(load "lib.carp")\n\n(defn main []\n  (IO.println &(str (Lib.tw'
        path = self.root / "project.carp"
        self.server.open(path, text)
        self.assertIn("Lib.twice", self.server.complete(path, text, "Lib.tw"))

    def test_completion_offers_locals_and_core(self):
        self.start()
        text = "(defn add [first-number second-number]\n  (Int.+ fir (String.len \"\")))\n"
        path = self.write("project.carp", text)
        self.server.open(path)
        self.assertIn("first-number", self.server.complete(path, text, "Int.+ fir"))
        self.assertIn("String.length", self.server.complete(path, text, "String.len"))

    def test_completion_inside_a_module_offers_its_own_functions(self):
        self.start()
        text = "(defmodule Lib\n  (defn twice [x] (Int.+ x x))\n  (defn four [] (twi 2)))\n"
        path = self.root / "lib.carp"
        self.server.open(path, text)
        self.assertIn("twice", self.server.complete(path, text, "(twi"))

    def test_definition_of_a_function_of_another_file_is_its_name_there(self):
        answer = self.start()
        self.assertTrue(answer["result"]["capabilities"].get("definitionProvider"))
        path = self.root / "project.carp"
        self.server.open(path)
        found = self.server.at("textDocument/definition", path, PROGRAM, "Lib.twice", 5)
        self.assertEqual(found["uri"], uri(self.root / "lib.carp"))
        self.assertEqual(text_at(LIBRARY, found["range"]), "twice")

    def test_definition_of_a_local_is_its_binder(self):
        self.start()
        text = '(load "lib.carp")\n(defn main []\n  (let [number (Lib.twice 2)]\n    (IO.println &(str number))))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        found = self.server.at("textDocument/definition", path, text, "number))")
        self.assertEqual(found["uri"], uri(path))
        self.assertEqual(found["range"]["start"], position(text, "number (Lib"))

    def test_definition_beside_a_name_is_null(self):
        self.start()
        path = self.root / "project.carp"
        self.server.open(path)
        self.assertIsNone(self.server.at("textDocument/definition", path, PROGRAM, "\n(defn", 0))

    def test_references_are_found_in_every_file(self):
        answer = self.start()
        self.assertTrue(answer["result"]["capabilities"].get("referencesProvider"))
        library = "(defmodule Lib\n  (defn twice [x] (Int.+ x x))\n  (defn four [] (twice 2)))\n"
        self.write("lib.carp", library)
        path = self.root / "project.carp"
        self.server.open(path)
        found = self.server.at("textDocument/references", path, PROGRAM, "Lib.twice", 5,
                               context={"includeDeclaration": True})
        places = sorted((Path(item["uri"]).name, item["range"]["start"]["line"]) for item in found)
        self.assertEqual(places, [("lib.carp", 1), ("lib.carp", 2), ("project.carp", 3)])
        uses = self.server.at("textDocument/references", path, PROGRAM, "Lib.twice", 5,
                              context={"includeDeclaration": False})
        self.assertEqual(len(uses), 2)

    def test_highlights_stay_in_the_file(self):
        self.start()
        text = '(load "lib.carp")\n(defn main []\n  (let [number (Lib.twice 2)]\n    (IO.println &(str (Int.+ number number)))))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        found = self.server.at("textDocument/documentHighlight", path, text, "number (Lib")
        self.assertEqual([text_at(text, item["range"]) for item in found], ["number"] * 3)

    def test_highlights_in_a_macro_call_are_the_written_names(self):
        self.start()
        path = self.write("project.carp", LOOP)
        self.server.open(path)
        found = self.server.at("textDocument/documentHighlight", path, LOOP, "sum 0")
        self.assertEqual([text_at(LOOP, item["range"]) for item in found], ["sum"] * 4)
        self.assertIsNone(self.server.at("textDocument/signatureHelp", path, LOOP, "0 (Array", 0))

    def test_rename_edits_the_definition_and_every_use(self):
        answer = self.start()
        self.assertTrue(answer["result"]["capabilities"]["renameProvider"]["prepareProvider"])
        path = self.root / "project.carp"
        self.server.open(path)
        prepared = self.server.at("textDocument/prepareRename", path, PROGRAM, "Lib.twice", 5)
        self.assertEqual(text_at(PROGRAM, prepared), "twice")
        found = self.server.at("textDocument/rename", path, PROGRAM, "Lib.twice", 5, newName="double")
        changes = found["changes"]
        self.assertEqual(sorted(Path(name).name for name in changes), ["lib.carp", "project.carp"])
        here = changes[uri(path)]
        self.assertEqual([(text_at(PROGRAM, edit["range"]), edit["newText"]) for edit in here],
                         [("twice", "double")])
        there = changes[uri(self.root / "lib.carp")]
        self.assertEqual([text_at(LIBRARY, edit["range"]) for edit in there], ["twice"])

    def test_rename_reaches_every_program_that_loads_the_file(self):
        check_text = '(load "lib.carp")\n(defn check [] (Lib.twice 3))\n'
        check = self.write("test/check.carp", check_text)
        lib = self.root / "lib.carp"
        self.start()
        self.server.open(check)
        self.server.open(lib)
        answer = self.server.at("textDocument/rename", lib, LIBRARY, "twice", newName="double")
        self.assertEqual(sorted(Path(key[7:]).name for key in answer["changes"]),
                         ["check.carp", "lib.carp", "project.carp"])
        found = self.server.at("textDocument/references", check, check_text, "Lib.twice", 5)
        self.assertEqual(sorted(Path(item["uri"][7:]).name for item in found),
                         ["check.carp", "lib.carp", "project.carp"])

    def test_rename_reaches_the_forms_that_say_something_about_the_name(self):
        self.start()
        text = ('(defmodule Lib\n  (doc twice "doubles `x`.")\n  (sig twice (Fn [Int] Int))\n'
                '  (defn twice [x] (Int.+ x x))\n  (private twice)\n  (defn four [] (twice 2)))\n'
                '(defn main [] (IO.println &(str (Lib.four))))\n')
        path = self.write("project.carp", text)
        self.server.open(path)
        found = self.server.at("textDocument/rename", path, text, "twice [x]", newName="double")
        edits = found["changes"][uri(path)]
        self.assertEqual(sorted(edit["range"]["start"]["line"] for edit in edits), [1, 2, 3, 4, 5])
        self.assertEqual({text_at(text, edit["range"]) for edit in edits}, {"twice"})
        hover = self.server.at("textDocument/hover", path, text, 'twice "doubles')
        self.assertEqual(hover["contents"]["value"],
                         "```carp\nLib.twice : (Fn [Int] Int)\n```\n\ndoubles `x`.")

    def test_rename_of_a_local_reaches_where_it_is_set(self):
        self.start()
        text = '(defn main []\n  (let-do [count 1]\n    (set! count (Int.+ count 1))\n    (IO.println &(str count))))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        found = self.server.at("textDocument/rename", path, text, "count 1]", newName="total")
        edits = found["changes"][uri(path)]
        self.assertEqual(sorted(edit["range"]["start"]["line"] for edit in edits), [1, 2, 2, 3])

    def test_a_core_function_cannot_be_renamed(self):
        self.start()
        path = self.root / "project.carp"
        self.server.open(path)
        self.assertIsNone(self.server.at("textDocument/prepareRename", path, PROGRAM, "IO.println", 4))
        self.assertIsNone(self.server.at("textDocument/rename", path, PROGRAM, "IO.println", 4, newName="say"))

    def test_definition_of_a_type_is_its_name_in_its_declaration(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        found = self.server.at("textDocument/definition", path, SHAPES, "[] Point)", 4)
        self.assertEqual(found["range"]["start"], position(SHAPES, "Point [x"))
        self.assertEqual(text_at(SHAPES, found["range"]), "Point")
        qualifier = self.server.at("textDocument/definition", path, SHAPES, "Point.init", 1)
        self.assertEqual(qualifier["range"], found["range"])

    def test_references_of_a_type_are_its_uses_its_module_and_its_qualified_names(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        found = self.server.at("textDocument/references", path, SHAPES, "Point [x",
                               context={"includeDeclaration": True})
        self.assertEqual(written(SHAPES, found),
                         [(line, "Point") for line in (0, 4, 5, 5, 6, 7, 13, 15)])

    def test_rename_of_a_type_edits_its_module_and_its_qualified_names(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        prepared = self.server.at("textDocument/prepareRename", path, SHAPES, "Point.sum &p", 1)
        self.assertEqual(text_at(SHAPES, prepared), "Point")
        found = self.server.at("textDocument/rename", path, SHAPES, "Point.sum &p", 1, newName="Vec")
        edits = found["changes"][uri(path)]
        self.assertEqual(written(SHAPES, edits),
                         [(line, "Point") for line in (0, 4, 5, 5, 6, 7, 13, 15)])
        self.assertEqual({edit["newText"] for edit in edits}, {"Vec"})

    def test_a_type_in_a_type_declaration_is_a_use_of_it(self):
        self.start()
        text = "(deftype Point [x Int])\n(deftype Line [from Point to Point])\n"
        path = self.write("project.carp", text)
        self.server.open(path)
        self.assertIn("Point", self.server.hover(path, text, "Point to"))
        found = self.server.at("textDocument/references", path, text, "Point to",
                               context={"includeDeclaration": True})
        self.assertEqual(written(text, found), [(0, "Point"), (1, "Point"), (1, "Point")])

    def test_a_module_is_defined_where_it_is_opened_and_renamed_with_its_uses(self):
        self.start()
        program = '(load "lib.carp")\n(use Lib)\n(defn main []\n  (IO.println &(str (Lib.twice (twice 2)))))\n'
        path = self.write("project.carp", program)
        self.server.open(path)
        found = self.server.at("textDocument/definition", path, program, "Lib.twice", 1)
        self.assertEqual(found["uri"], uri(self.root / "lib.carp"))
        self.assertEqual(text_at(LIBRARY, found["range"]), "Lib")
        renamed = self.server.at("textDocument/rename", path, program, "Lib.twice", 1, newName="Library")
        changes = renamed["changes"]
        self.assertEqual(written(program, changes[uri(path)]), [(1, "Lib"), (3, "Lib")])
        self.assertEqual(written(LIBRARY, changes[uri(self.root / "lib.carp")]), [(0, "Lib")])

    def test_definition_of_a_function_derived_from_a_type_is_what_it_derives_from(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        field = self.server.at("textDocument/definition", path, SHAPES, "Point.set-x", 7)
        self.assertEqual(field["range"]["start"], position(SHAPES, "x Int"))
        self.assertEqual(text_at(SHAPES, field["range"]), "x")
        case = self.server.at("textDocument/definition", path, SHAPES, "Shape.Circle r", 7)
        self.assertEqual(case["range"]["start"], position(SHAPES, "Circle [Int]"))
        made = self.server.at("textDocument/definition", path, SHAPES, "Point.init", 7)
        self.assertEqual(made["range"]["start"], position(SHAPES, "Point [x"))

    def test_references_of_a_derived_function_are_its_own_uses(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        setter = self.server.at("textDocument/references", path, SHAPES, "Point.set-x", 7,
                                context={"includeDeclaration": True})
        self.assertEqual(written(SHAPES, [found["range"] for found in setter]),
                         [(0, "x"), (13, "set-x")])
        made = self.server.at("textDocument/references", path, SHAPES, "Point.init", 7,
                              context={"includeDeclaration": False})
        self.assertEqual(written(SHAPES, [found["range"] for found in made]), [(7, "init")])
        field = self.server.at("textDocument/references", path, SHAPES, "x Int", 0,
                               context={"includeDeclaration": False})
        self.assertEqual(written(SHAPES, [found["range"] for found in field]), [(5, "x")])

    def test_rename_of_a_field_renames_the_functions_derived_from_it(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        prepared = self.server.at("textDocument/prepareRename", path, SHAPES, "Point.set-x", 7)
        self.assertEqual(prepared["start"], position(SHAPES, "Point.set-x", 10))
        self.assertEqual(text_at(SHAPES, prepared), "x")
        found = self.server.at("textDocument/rename", path, SHAPES, "Point.set-x", 7, newName="left")
        edits = found["changes"][uri(path)]
        self.assertEqual(written(SHAPES, edits), [(0, "x"), (5, "x"), (13, "x")])
        self.assertEqual({edit["newText"] for edit in edits}, {"left"})

    def test_rename_of_a_case_edits_its_patterns_and_its_calls(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        found = self.server.at("textDocument/rename", path, SHAPES, "Circle [Int]", newName="Round")
        self.assertEqual(written(SHAPES, found["changes"][uri(path)]),
                         [(2, "Circle"), (10, "Circle"), (14, "Circle")])

    def test_a_function_named_after_nothing_in_its_type_cannot_be_renamed(self):
        self.start()
        path = self.write("project.carp", SHAPES)
        self.server.open(path)
        self.assertIsNone(self.server.at("textDocument/prepareRename", path, SHAPES, "Point.init", 7))
        self.assertIsNone(self.server.at("textDocument/rename", path, SHAPES, "Point.init", 7, newName="make"))

    def test_definition_of_a_macro_is_its_name_in_its_definition(self):
        self.start()
        path = self.write("project.carp", TOOLS)
        self.server.open(path)
        found = self.server.at("textDocument/definition", path, TOOLS, "(twice (IO", 2)
        self.assertEqual(found["range"]["start"], position(TOOLS, "twice [form]"))
        member = self.server.at("textDocument/definition", path, TOOLS, "Tools.bump", 7)
        self.assertEqual(member["range"]["start"], position(TOOLS, "bump [form]"))
        helper = self.server.at("textDocument/definition", path, TOOLS, "(wrap form)", 2)
        self.assertEqual(helper["range"]["start"], position(TOOLS, "wrap [form]"))

    def test_references_of_a_macro_are_its_definition_and_its_calls(self):
        self.start()
        path = self.write("project.carp", TOOLS)
        self.server.open(path)
        found = self.server.at("textDocument/references", path, TOOLS, "twice [form]",
                               context={"includeDeclaration": True})
        self.assertEqual(written(TOOLS, found), [(3, "twice"), (5, "twice")])
        helper = self.server.at("textDocument/references", path, TOOLS, "wrap [form]",
                                context={"includeDeclaration": True})
        self.assertEqual(written(TOOLS, helper), [(1, "wrap"), (2, "wrap")])

    def test_rename_of_a_macro_edits_its_definition_and_its_calls(self):
        self.start()
        path = self.write("project.carp", TOOLS)
        self.server.open(path)
        prepared = self.server.at("textDocument/prepareRename", path, TOOLS, "Tools.bump", 7)
        self.assertEqual(text_at(TOOLS, prepared), "bump")
        found = self.server.at("textDocument/rename", path, TOOLS, "Tools.bump", 7, newName="raise")
        self.assertEqual(written(TOOLS, found["changes"][uri(path)]), [(2, "bump"), (5, "bump")])
        module = self.server.at("textDocument/rename", path, TOOLS, "Tools.bump", 1, newName="Kit")
        self.assertEqual(written(TOOLS, module["changes"][uri(path)]), [(0, "Tools"), (5, "Tools")])

    def test_a_core_macro_cannot_be_renamed(self):
        self.start()
        path = self.write("project.carp", LOOP)
        self.server.open(path)
        self.assertIsNone(self.server.at("textDocument/prepareRename", path, LOOP, "(for [i", 2))
        found = self.server.at("textDocument/definition", path, LOOP, "(for [i", 2)
        self.assertTrue(found["uri"].endswith("Array.carp"))

    def test_completion_resolves_the_documentation_of_an_item(self):
        answer = self.start()
        self.assertTrue(answer["result"]["capabilities"]["completionProvider"]["resolveProvider"])
        text = ('(doc twice "doubles `x`.")\n(defn twice [x] (Int.+ x x))\n'
                "(defn main [] (IO.println &(str (twi 2))))\n")
        path = self.write("project.carp", text)
        self.server.open(path)
        item = self.server.complete(path, text, "(twi")["twice"]
        resolved = self.server.request("completionItem/resolve", item)["result"]
        self.assertEqual(resolved["label"], "twice")
        self.assertEqual(resolved["documentation"], {"kind": "markdown", "value": "doubles `x`."})
        core = self.server.complete(path, text, "IO.println")["IO.println"]
        self.assertIn("documentation", self.server.request("completionItem/resolve", core)["result"])

    def test_document_symbols_list_the_definitions_of_a_file(self):
        answer = self.start()
        self.assertTrue(answer["result"]["capabilities"].get("documentSymbolProvider"))
        text = "(deftype Point [x Int y Int])\n(defmodule Lib\n  (def base 2)\n  (defn twice [x] (Int.* x base)))\n(defn main [] 0)\n"
        path = self.write("project.carp", text)
        self.server.open(path)
        self.server.settled(uri(path))
        found = self.server.request("textDocument/documentSymbol",
                                    {"textDocument": {"uri": uri(path)}}, timeout=120)["result"]
        self.assertEqual([(item["name"], item["detail"]) for item in found],
                         [("Point", "deftype"), ("Lib", "defmodule"), ("Lib.base", "def"),
                          ("Lib.twice", "defn"), ("main", "defn")])
        self.assertEqual(found[1]["range"]["end"]["line"], 3)

    def test_signature_help_shows_the_call_being_written(self):
        answer = self.start()
        self.assertIn("signatureHelpProvider", answer["result"]["capabilities"])
        text = '(defn add [a b] (Int.+ a b))\n(defn main [] (IO.println &(str (add 1 2))))\n'
        path = self.write("project.carp", text)
        self.server.open(path)
        found = self.server.at("textDocument/signatureHelp", path, text, "2))))", 0)
        signature = found["signatures"][0]
        self.assertEqual(signature["label"], "add : (Fn [Int Int] Int)")
        self.assertEqual(found["activeParameter"], 1)
        start, end = signature["parameters"][1]["label"]
        self.assertEqual(signature["label"][start:end], "Int")
        self.assertEqual(len(signature["parameters"]), 2)

    def test_signature_help_works_in_an_unfinished_call(self):
        self.start()
        text = '(defn add [a b] (Int.+ a b))\n(defn main [] (add 1 '
        path = self.root / "project.carp"
        self.server.open(path, text)
        found = self.server.at("textDocument/signatureHelp", path, text, "add 1 ", len("add 1 "))
        self.assertEqual(found["signatures"][0]["label"].split(" : ")[0], "add")
        self.assertEqual(found["activeParameter"], 1)

    def test_closing_a_file_clears_its_diagnostics(self):
        self.start()
        path = self.root / "lib.carp"
        self.server.open(path, "(defmodule Lib\n  (defn twice [x] (Int.+ x \"no\")))\n")
        self.server.diagnostics(uri(path), has_error)
        self.server.notify("textDocument/didClose", {"textDocument": {"uri": uri(path)}})
        self.assertEqual(self.server.diagnostics(uri(path), is_clean), [])

    def test_compile_time_output_stays_off_the_protocol_stream(self):
        self.start()
        path = self.write("project.carp",
                          '(defmacro noisy []\n  (do (macro-log "printed while compiling") 1))\n'
                          "(defn main [] (IO.println &(str (noisy))))\n")
        self.server.open(path)
        self.assertEqual(self.server.diagnostics(uri(path)), [])
        self.assertEqual(self.server.stop(), 0)
        self.assertEqual(self.server.garbage, [])

    def test_a_burst_of_edits_ends_on_the_last_text(self):
        self.start()
        path = self.root / "lib.carp"
        self.server.open(path)
        for i in range(10):
            self.server.change(path, "(defmodule Lib\n  (defn twice [x] (Int.+ x \"%d\")))\n" % i)
        self.server.change(path, LIBRARY)
        answer = self.server.request("textDocument/noSuchThing", {}, timeout=120)
        self.assertEqual(answer["error"]["code"], -32601)
        self.server.change(path, LIBRARY)
        self.assertEqual(self.server.diagnostics(uri(path), is_clean), [])

    def test_memory_does_not_grow_with_the_number_of_checks(self):
        self.start()
        path = self.root / "lib.carp"
        broken = "(defmodule Lib\n  (defn twice [x] (String.length x)))\n"
        program = uri(self.root / "project.carp")
        self.server.open(path)
        self.server.diagnostics(uri(path))

        def check_twice():
            self.server.change(path, broken)
            self.server.diagnostics(program, has_error)
            self.server.change(path, LIBRARY)
            self.server.diagnostics(program, is_clean)

        for _ in range(3):
            check_twice()
        early = self.server.held_kilobytes()
        for _ in range(12):
            check_twice()
        late = self.server.held_kilobytes()
        self.assertLess(late, early + 64 * 1024,
                        "24 more checks grew the server from %d MB to %d MB"
                        % (early // 1024, late // 1024))


if __name__ == "__main__":
    unittest.main()
