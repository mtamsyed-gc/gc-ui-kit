"""GC UI kit tests: tokens and contrast, JS lint, glossary schema, the server on a fake tool. Plain Python.

    py tests/test_kit.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT / "tools"))
import build_tokens as BT  # noqa: E402
import gc_server as GS  # noqa: E402
import vendor as VD  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


# ---------------------------------------------------------------- 1. tokens
def test_tokens():
    tokens = json.loads((ROOT / "kit" / "gc_tokens.json").read_text(encoding="utf-8"))
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        bad = BT.check_pairs(tokens)
    check(not bad, f"every contrast pair passes in light and dark ({len(tokens['contrast_pairs'])} pairs)")
    check((ROOT / "kit" / "gc_tokens.css").read_text(encoding="utf-8") == BT.build(tokens), "gc_tokens.css is built from gc_tokens.json")
    css = (ROOT / "kit" / "gc_ui.css").read_text(encoding="utf-8")
    literal = [m.group(0) for m in re.finditer(r"#[0-9a-fA-F]{3,8}\b", css)]
    check(not literal, f"gc_ui.css has no literal colours (found {literal[:3]})")
    check("prefers-reduced-motion" in css and ":focus-visible" in css and ".skip" in css, "reduced motion, focus ring and skip link present")


# ---------------------------------------------------------------- 2. JS lint
def test_js():
    js = (ROOT / "kit" / "gc_ui.js").read_text(encoding="utf-8")
    bad = re.findall(r"(?<![\w.])(?:window\.)?(alert|confirm|prompt)\(", js)
    # the kit's own confirm()/prompt() are defined as functions and called bare: allow definitions and the kit's calls
    calls = [m for m in re.finditer(r"(?<![\w.])(alert)\(", js)]
    check(not calls, "no window.alert in gc_ui.js")
    check("window.confirm" not in js and "window.prompt" not in js, "no window.confirm / window.prompt")
    check("aria-live" in js and "aria-expanded" in js and "role:" in js, "ARIA live region, expanded state and roles present")
    r = subprocess.run(["node", "--check", str(ROOT / "kit" / "gc_ui.js")], capture_output=True, text=True) if shutil.which("node") else None
    check(r is None or r.returncode == 0, "node --check gc_ui.js" + ("" if r is None else (": " + r.stderr.strip()[:200])))
    # 1.2.1: VERSION, the page's KIT and the server's KIT_VERSION are one number (a tool test compares them)
    ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    srv = (ROOT / "kit" / "gc_server.py").read_text(encoding="utf-8")
    check(f'const KIT = "{ver}"' in js and f'KIT_VERSION = "{ver}"' in srv, f"VERSION {ver} = gc_ui.js KIT = gc_server.py KIT_VERSION")
    # 1.2.1: runButton waits for an async args dialog, sends its answers, and a cancelled dialog starts no run
    r = subprocess.run(["node", str(ROOT / "tests" / "js_runbutton.js")], capture_output=True, text=True) if shutil.which("node") else None
    check(r is None or r.returncode == 0, "runButton awaits its dialog" + ("" if r is None else (": " + (r.stdout + r.stderr).strip()[:300])))


# ---------------------------------------------------------------- 3. glossary
def test_glossary():
    g = json.loads((ROOT / "kit" / "common_glossary.json").read_text(encoding="utf-8"))
    terms = [e["term"].lower() for e in g]
    check(len(terms) == len(set(terms)), "glossary terms unique")
    bad = [e["term"] for e in g if not e.get("definition") or len(re.split(r"(?<=[.!?])\s+", e["definition"].strip())) > 3]
    check(not bad, f"definitions present and at most ~2-3 sentences ({bad[:3]})")
    cats = {e.get("category") for e in g}
    check(cats <= {"data", "method", "treaty", "check", "file", "general"}, f"categories in the schema ({cats})")
    known = set(terms) | {a.lower() for e in g for a in e.get("aliases", [])}
    dangling = [(e["term"], s) for e in g for s in e.get("see_also", []) if s.lower() not in known]
    check(not dangling, f"see_also entries resolve ({dangling[:3]})")


# ---------------------------------------------------------------- 4. server on a fake tool
def make_fake(tmp: Path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    client = tmp / "client"
    (client / "02_Inputs").mkdir(parents=True)
    (client / "01_Info").mkdir()
    (client / "out" / "csv").mkdir(parents=True)
    (client / "docs").mkdir()
    (client / "secret").mkdir()
    (client / "secret" / "x.csv").write_text("a,b\n1,2\n")
    (client / "out" / "csv" / "t.csv").write_text("code,severity,n\nA1,STOP,3\nB2,FLAG,1\nC3,OK,0\n", encoding="utf-8")
    (client / "docs" / "guide.md").write_text("# Guide\n\n## Mapping assist\nThe prompt text.\n\n## Other\nno\n", encoding="utf-8")
    wb = Workbook()
    ws = wb.active
    ws.title = "Settings"
    ws.append(["Setting", "Value", "Note", "Check"])
    ws.append(["payer", "ABC", "short name", "ok"])
    ws.append(["start", "2026-01-01", "date", "ok"])
    ws.append(["mode", "SIMPLE", "pick", "ok"])
    yellow = PatternFill("solid", fgColor="FFFFF2CC")
    red = PatternFill("solid", fgColor="FFC00000")
    blue = PatternFill("solid", fgColor="FFDDEBF7")
    for r in range(2, 5):
        ws.cell(row=r, column=2).fill = yellow
        ws.cell(row=r, column=3).fill = blue
        ws.cell(row=r, column=4).fill = red
    dv = DataValidation(type="list", formula1='"SIMPLE,FULL"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("B4")
    ws2 = wb.create_sheet("Ref")
    ws2.append(["Code"])
    for i in range(5):
        ws2.append([f"R{i}"])
    wb.save(client / "02_Inputs" / "Book.xlsx")
    ui = tmp / "ui"
    (ui / "fake").mkdir(parents=True)
    shutil.copytree(ROOT / "kit", ui / "kit")
    script = ui / "fake" / "step.py"
    script.write_text("import sys,time,os\nprint('step', sys.argv[1:], 'ENV', os.environ.get('FAKE_CLIENT')); time.sleep(float(sys.argv[1]) if sys.argv[1:] else 0); print('DONE')\nsys.exit(int(sys.argv[2]) if len(sys.argv)>2 else 0)\n")
    (ui / "fake" / "plugin.py").write_text("def state(tool, runner):\n    return {'hello': tool.client.name}\n"
                                           "def api_echo(tool, q):\n    return {'echo': q.get('x')}\n"
                                           "def api_half(tool, q):\n    import zipfile\n    raise zipfile.BadZipFile('File is not a zip file')\n"
                                           "WRITE_ROUTES = {'notes': '02_Inputs/notes.json', 'evil': 'secret/x.csv', 'nowrite': '02_Inputs/never.json'}\n"
                                           "def post_notes(tool, body, out):\n"
                                           "    import json\n"
                                           "    t = body.get('text', '')\n"
                                           "    if 'bad' in t: return {'problems': [['S-X1', 'bad text'], ['S-X2', 'second']]}\n"
                                           "    if 'raise' in t: raise ValueError('raised refusal')\n"
                                           "    out.write_text(json.dumps({'text': t}), encoding='utf-8')\n"
                                           "    return {'saved': len(t)}\n"
                                           "def post_evil(tool, body, out):\n    out.write_text('x')\n    return {}\n"
                                           "def post_nowrite(tool, body, out):\n    return {}\n"
                                           "def workbooks(tool):\n    return {'disc': {'path': '02_Inputs/Book.xlsx', 'title': 'Discovered'}, 'book': {'path': 'wrong', 'title': 'clash'}, 'bad id!': {'path': 'x'}}\n"
                                           "def sheet_help(tool, wid, sheet, columns):\n"
                                           "    if sheet != 'Settings': return {}\n"
                                           "    for c in columns:\n"
                                           "        if c['name'] == 'Value': c['description'] = 'the value'; c['required'] = True\n"
                                           "    return {'columns': columns, 'key_col': 1, 'value_col': 2, 'rows_help': {'payer': {'description': 'payer code', 'required': True, 'options': ['ABC', 'XYZ']}}, 'note': 'help note'}\n")
    (ui / "fake" / "glossary.json").write_text(json.dumps([{"term": "Burning cost", "definition": "Tool override.", "category": "method"},
                                                            {"term": "Payer tab", "definition": "The payer sheet.", "category": "file"}]))
    (ui / "fake" / "index.html").write_text("<!doctype html><title>fake</title>")
    manifest = {"name": "fake", "title": "Fake tool", "version": "0.1", "kit": "kit", "plugin": "plugin.py",
                "allowed_roots": ["02_Inputs", "01_Info", "out", "docs"], "state_dir": "ui_state", "lenai_dir": "07_LenAI",
                "watch_files": {"t": "out/csv/t.csv", "missing": "out/none.csv"},
                "editable_workbooks": {"book": {"path": "02_Inputs/Book.xlsx", "title": "Book", "readonly_sheets": ["Ref"]},
                                       "part": {"path": "02_Inputs/Book.xlsx", "title": "Book, first rows", "max_rows": 2}},
                "actions": {"step": {"title": "Step", "command": ["{py}", str(script), "0.05"], "args": {"rc": {"choices": ["0", "1", "2"]}},
                                     "backup_before": ["02_Inputs/Book.xlsx"]},
                            "pos": {"title": "Pos", "command": ["{py}", str(script), "0"], "args": {"a": {"positional": True, "default": "-"}, "b": {"positional": True, "pattern": "[0-9]+"}}},
                            "path": {"title": "Path", "command": ["{py}", str(script), "0"], "args": {"f": {"positional": True, "rel_path": True}}, "env": {"FAKE_CLIENT": "{client}"}},
                            "slow": {"title": "Slow", "command": ["{py}", str(script), "30"]}},
                "lenai": {"map": {"title": "Mapping assist", "prompt_file": "docs/guide.md", "prompt_section": "Mapping assist",
                                  "attach": ["02_Inputs/Book.xlsx", "01_Info/none.csv"], "expected_return": "A digest.", "return_to": "02_Inputs"}},
                "glossary": ["kit/common_glossary.json", "glossary.json"], "doc_root": "{ui}/.."}
    (ui.parent / "KITDOC.md").write_text("# kit doc\n")
    (ui / "fake" / "manifest.json").write_text(json.dumps(manifest))
    return client, ui / "fake" / "manifest.json"


class Srv:
    def __init__(self, manifest, client):
        self.httpd = None
        ev = threading.Event()
        def ready(h):
            self.httpd = h; ev.set()
        self.t = threading.Thread(target=GS.serve, args=(manifest, client, 0, False), kwargs={"ready": ready}, daemon=True)
        self.t.start()
        ev.wait(5)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def get(self, path):
        with urllib.request.urlopen(self.url + path) as r:
            return r.status, json.loads(r.read()) if r.headers.get_content_type() == "application/json" else r.read()

    def post(self, path, body):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def geterr(self, path):
        try:
            return self.get(path)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def stop(self):
        self.httpd.shutdown()


def test_server():
    os.environ["GC_UI_TEST"] = "1"
    tmp = Path(tempfile.mkdtemp(prefix="gckit_"))
    client, manifest = make_fake(tmp)
    s = Srv(manifest, client)
    try:
        st, m = s.get("/api/manifest")
        check(st == 200 and m["name"] == "fake" and m["_server"]["kit"] == GS.KIT_VERSION, "manifest served with server info")
        st, b = s.get("/kit/gc_ui.css")
        check(st == 200 and b"gc-header" in b, "kit css served")
        st, j = s.geterr("/kit/../fake/manifest.json")
        check(st in (400, 404), "kit path traversal refused")
        st, j = s.get("/api/state")
        check(j["plugin"] == {"hello": "client"} and j["files"]["t"]["exists"] and not j["files"]["missing"]["exists"], "state: plugin + watched files")
        check(j["workbooks"]["book"]["exists"] and not j["workbooks"]["book"]["in_use"], "state: workbook present, not in use")
        # tables
        st, j = s.get("/api/table?path=out/csv/t.csv")
        check(j["columns"] == ["code", "severity", "n"] and j["n_rows"] == 3, "csv table")
        st, j = s.get("/api/table?path=out/csv/t.csv&q=flag")
        check(j["n_rows"] == 1 and j["rows"][0][0] == "B2", "csv table filter")
        st, j = s.geterr("/api/table?path=secret/x.csv")
        check(st == 404, "table outside allowed roots refused")
        st, j = s.geterr("/api/table?path=../client/secret/x.csv")
        check(st == 404, "table path traversal refused")
        st, j = s.get("/api/table?path=02_Inputs/Book.xlsx&sheet=Ref")
        check(j["sheet"] == "Ref" and j["n_rows"] == 5, "xlsx table by sheet")
        # docs
        st, b = s.get("/doc/docs/guide.md")
        check(st == 200 and b"Mapping assist" in b, "doc served")
        st, j = s.geterr("/doc/secret/x.csv")
        check(st == 404, "doc outside roots refused")
        # glossary merge
        st, j = s.get("/api/glossary")
        bc = [e for e in j["entries"] if e["term"] == "Burning cost"]
        check(len(bc) == 1 and bc[0]["definition"] == "Tool override." and any(e["term"] == "Payer tab" for e in j["entries"]), "glossary: tool entry overrides common, tool terms added")
        # workbook + sheet
        st, j = s.get("/api/workbook?id=book")
        check([x["name"] for x in j["sheets"]] == ["Settings", "Ref"] and j["sheets"][1]["readonly"], "workbook info with read-only sheet")
        st, j = s.get("/api/sheet?id=book&sheet=Settings")
        cols = j["columns"]
        n_all = j["n_rows"]
        check(j["beyond"] == 0, "1.3.8: a sheet read to its end has nothing beyond")
        st, part = s.get("/api/sheet?id=part&sheet=Settings")
        check(part["n_rows"] == 2 and part["beyond"] == n_all - 2 and part["last_read"] == 3,
              f"1.3.8: the filled rows below the last one read are counted ({part['n_rows']}, {part['beyond']} of {n_all})")
        check([c["kind"] for c in cols] == ["text", "input", "optional", "check"], f"column kinds from fills ({[c['kind'] for c in cols]})")
        check(cols[1].get("description") == "the value" and j.get("rows_help", {}).get("payer", {}).get("options") == ["ABC", "XYZ"] and j.get("note") == "help note", "plugin sheet_help merged (columns, rows_help, note)")
        st, e = s.get("/api/plugin/echo?x=7")
        check(st == 200 and e == {"echo": "7"}, "plugin GET route")
        st, e = s.geterr("/api/plugin/nope")
        check(st == 404, "unknown plugin route 404")
        st, cp = s.post("/api/copy", {"path": "out/csv/t.csv"})
        check(st == 200 and cp["path"].startswith("out/csv/t_") and (client / cp["path"]).exists(), f"copy endpoint ({cp})")
        st, cp = s.post("/api/copy", {"path": "secret/x.csv"})
        check(st == 404, "copy outside roots refused")
        check(cols[1]["options"] == ["SIMPLE", "FULL"], f"options from the data validation ({cols[1]['options']})")
        check(cols[3]["locked"] and not cols[1]["locked"], "check column locked")
        check(j["rows"][1]["v"][1] == "2026-01-01", f"date cell read as yyyy-mm-dd ({j['rows'][1]['v'][1]})")
        # save: locked column refused, formula refused, ok with backup, mtime conflict, lock file
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j["mtime_ts"], "edits": [{"row": 2, "col": 4, "value": "x"}]})
        check(st == 400 and "not editable" in j["error"], "save into a check column refused")
        st, j0 = s.get("/api/sheet?id=book&sheet=Settings")
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j0["mtime_ts"],
                                           "edits": [{"row": 2, "col": 2, "value": "XYZ"}, {"row": 4, "col": 2, "value": "FULL"}, {"row": 3, "col": 2, "value": "2026-02-01"}],
                                           "appends": [["note", "7", "", ""]]})
        check(st == 200 and j["changed"] == 4 and j.get("backup", "").startswith("02_Inputs/_ui_backup/"), f"save ok with backup ({j})")
        from openpyxl import load_workbook
        wb = load_workbook(client / "02_Inputs" / "Book.xlsx")
        ws = wb["Settings"]
        check(ws["B2"].value == "XYZ" and ws["B4"].value == "FULL" and ws["B3"].value.year == 2026 and ws["B3"].value.month == 2, "saved values typed (text, list, date)")
        check(ws["A5"].value == "note" and ws["B5"].value == 7 and ws["B5"].fill.fgColor.rgb in GS.INPUT_FILLS, "appended row typed and styled like the first data row")
        check(len(ws.data_validations.dataValidation) == 1, "data validation survives the save")
        wb.close()
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j0["mtime_ts"], "edits": [{"row": 2, "col": 2, "value": "Q"}]})
        check(st == 409 and "changed on disk" in j["error"], "stale mtime refused (409)")
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j0["mtime_ts"], "force": True, "edits": [{"row": 2, "col": 2, "value": "Q"}]})
        check(st == 200, "force save after a conflict")
        # 1.2.2: an operator picked or typed ('=', '<>') is stored as text, never as a formula, and stays editable
        st, j1 = s.get("/api/sheet?id=book&sheet=Settings")
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j1["mtime_ts"], "edits": [{"row": 2, "col": 3, "value": "="}], "appends": [["op", "", "<>", ""]]})
        wb = load_workbook(client / "02_Inputs" / "Book.xlsx")
        ws = wb["Settings"]
        last = ws.max_row
        check(st == 200 and ws["C2"].value == "=" and ws["C2"].data_type == "s" and ws.cell(last, 3).value == "<>", f"'=' saved as text, not a formula ({ws['C2'].value!r}, {ws['C2'].data_type})")
        wb.close()
        st, j1 = s.get("/api/sheet?id=book&sheet=Settings")
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j1["mtime_ts"], "edits": [{"row": 2, "col": 3, "value": "=<"}]})
        check(st == 200, f"a cell holding '=' as text is edited again ({j})")
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Ref", "mtime": None, "edits": [{"row": 2, "col": 1, "value": "Q"}]})
        check(st == 400 and "read-only" in j["error"], "read-only sheet refused")
        lock = client / "02_Inputs" / "~$Book.xlsx"
        lock.write_text("x")
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": None, "force": True, "edits": [{"row": 2, "col": 2, "value": "Z"}]})
        check(st == 409 and "open in Excel" in j["error"], "save refused while Excel holds the file")
        st, j = s.get("/api/state")
        check(j["workbooks"]["book"]["in_use"], "state shows the workbook in use")
        lock.unlink()
        baks = list((client / "02_Inputs" / "_ui_backup").glob("Book_*.xlsx"))
        check(len(baks) == 4, f"one backup per save: four kept ({len(baks)})")
        nb = len(baks)
        # open
        st, j = s.post("/api/open", {"path": "02_Inputs/Book.xlsx"})
        check(st == 200 and j["ok"], "open an allowed workbook")
        st, j = s.post("/api/open", {"path": "secret/x.csv"})
        check(st == 404, "open outside roots refused")
        (client / "out" / "deck.pptx").write_text("x")
        st, j = s.post("/api/open", {"path": "out/deck.pptx"})
        check(st == 200 and j["ok"], "1.3.8: a PowerPoint file opens from the page")
        (client / "out" / "run.cmd").write_text("x")
        st, j = s.post("/api/open", {"path": "out/run.cmd"})
        check(st == 403, "open a script refused")
        st, j = s.post("/api/open", {"path": "."})
        check(st == 200 and j["ok"], f"open the client folder itself ('.', 1.2.2) ({j})")
        st, j = s.post("/api/open", {"path": "./secret/x.csv"})
        check(st == 404, "a file under the client root but outside the roots still refused")
        # lenai
        st, j = s.post("/api/lenai", {"id": "map"})
        check(st == 200 and j["attached"] == ["Book.xlsx"] and j["missing"] == ["01_Info/none.csv"], f"lenai folder prepared ({j})")
        f = client / j["folder"]
        check((f / "PROMPT.md").read_text().startswith("## Mapping assist") and "Other" not in (f / "PROMPT.md").read_text(), "prompt = the named section only")
        check((f / "ATTACH" / "Book.xlsx").exists() and (f / "README.md").exists() and (f / "EXPECTED_RETURN.md").read_text() == "A digest.", "ATTACH, README, EXPECTED_RETURN written")
        # runs
        st, j = s.post("/api/run", {"action": "step", "args": {"rc": "0"}})
        check(st == 200 and j["run"]["action"] == "step", "run started")
        for _ in range(60):
            time.sleep(0.1)
            st, l = s.get("/api/log")
            if not l["running"]:
                break
        check(not l["running"] and l["run"]["rc"] == 0 and any("DONE" in x for x in l["lines"]), f"run finished rc 0 with log ({l['run']['rc']})")
        check(len(list((client / "02_Inputs" / "_ui_backup").glob("Book_*.xlsx"))) == nb + 1 and l["run"]["backups"], "backup_before kept a copy before the run")
        st, j = s.post("/api/run", {"action": "step", "args": {"rc": "9"}})
        check(st == 400 and "not one of" in j["error"], "bad choice argument refused")
        st, j = s.post("/api/run", {"action": "pos", "args": {"b": "x"}})
        check(st == 400 and "not a valid value" in j["error"], "positional pattern refused")
        rn = GS.Runner(GS.Tool(manifest, client))
        cmd = rn.command(rn.tool.action("pos"), {"b": "12"})
        check(cmd[-2:] == ["-", "12"], f"positional defaults and order ({cmd[-2:]})")
        st, j = s.post("/api/run", {"action": "nope"})
        check(st == 400, "unknown action refused")
        # 1.2.0: rel_path positional, env, plugin workbooks
        cmd = rn.command(rn.tool.action("path"), {"f": "02_Inputs/Book.xlsx"})
        check(cmd[-1] == str((client / "02_Inputs" / "Book.xlsx").resolve()), f"rel_path arg passed absolute ({cmd[-1]})")
        for bad in ("secret/x.csv", "../x", "02_Inputs/none.xlsx"):
            try:
                rn.command(rn.tool.action("path"), {"f": bad}); check(False, f"rel_path outside / missing refused ({bad})")
            except ValueError:
                check(True, f"rel_path outside / missing refused ({bad})")
        wbs = rn.tool.workbooks()
        check("disc" in wbs and wbs["book"]["title"] == "Book" and "bad id!" not in wbs, f"plugin workbooks merged, manifest wins, bad ids dropped ({sorted(wbs)})")
        st, j = s.get("/api/workbook?id=disc")
        check(st == 200 and j["exists"] and [x["name"] for x in j["sheets"]] == ["Settings", "Ref"], "discovered workbook served")
        st, j = s.get("/api/state")
        check("disc" in j["workbooks"], "discovered workbook in state")
        st, b = s.get("/doc/KITDOC.md")
        check(st == 200 and b"kit doc" in b, "doc served from doc_root")
        check(s.geterr("/doc/../KITDOC.md")[0] in (400, 404) and s.geterr("/doc/kit/gc_server.py")[0] == 404, "doc_root escape and non-doc refused")
        st, j = s.post("/api/run", {"action": "path", "args": {"f": "02_Inputs/Book.xlsx"}})
        for _ in range(60):
            time.sleep(0.1)
            st, l = s.get("/api/log")
            if not l["running"]:
                break
        check(any(f"ENV {client.resolve()}" in x for x in l["lines"]), "action env {client} substituted")
        st, j = s.post("/api/run", {"action": "step", "args": {"rc": "2"}})
        for _ in range(60):
            time.sleep(0.1)
            st, l = s.get("/api/log")
            if not l["running"]:
                break
        check(l["run"]["rc"] == 2, "exit code 2 recorded")
        st, j = s.post("/api/run", {"action": "slow"})
        st, j2 = s.post("/api/run", {"action": "step"})
        check(st == 409 and "already in progress" in j2["error"], "second run refused while one runs")
        st, j = s.post("/api/stop", {})
        for _ in range(50):
            time.sleep(0.1)
            st, l = s.get("/api/log")
            if not l["running"]:
                break
        check(not l["running"] and l["run"]["rc"] != 0, "stop terminates the run")
        st, j = s.get("/api/runs")
        check(len(j["runs"]) == 4, f"run history kept ({len(j['runs'])})")
        acts = (client / "ui_state" / "ui_actions.log").read_text()
        check("run step" in acts and "save book/Settings" in acts and "lenai map" in acts and "open 02_Inputs/Book.xlsx" in acts, "ui_actions.log audits run, save, lenai, open")
        # nothing deleted / written outside the allowed places
        check((client / "secret" / "x.csv").exists() and (client / "out" / "csv" / "t.csv").exists(), "client files untouched")
    finally:
        s.stop()
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- 1.3.2 another site cannot use the page's server
def raw(url, path, method="GET", body=None, headers=None):
    req = urllib.request.Request(url + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_guards():
    os.environ["GC_UI_TEST"] = "1"
    tmp = Path(tempfile.mkdtemp(prefix="gckit_guard_"))
    client, manifest = make_fake(tmp)
    s = Srv(manifest, client)
    port = s.httpd.server_address[1]
    try:
        src = client / "out" / "csv" / "t.csv"
        before = sorted(x.name for x in src.parent.iterdir())
        js = json.dumps({"path": "out/csv/t.csv"}).encode()
        st, h, _ = raw(s.url, "/api/copy", "POST", js, {"Content-Type": "text/plain", "Origin": "https://evil.example"})
        check(st == 403, f"a text/plain POST from another site is refused ({st})")
        st, h, _ = raw(s.url, "/api/copy", "POST", js, {"Content-Type": "text/plain"})
        check(st == 415, f"a POST that is not application/json is refused ({st})")
        st, h, _ = raw(s.url, "/api/copy", "POST", js, {"Content-Type": "application/json", "Origin": "null"})
        check(st == 403, f"Origin null (a sandboxed frame or a page from disk) is refused ({st})")
        st, h, _ = raw(s.url, "/api/copy", "POST", js, {"Content-Type": "application/json", "Origin": f"http://localhost:{port + 1}"})
        check(st == 403, f"another local page (other port) is refused ({st})")
        check(sorted(x.name for x in src.parent.iterdir()) == before, "nothing was copied by a refused request")
        st, h, b = raw(s.url, "/api/table?path=out/csv/t.csv", headers={"Origin": "null"})
        check(st == 403 and not any(k.lower().startswith("access-control") for k in h), "a read from Origin null is refused, no CORS header")
        st, h, b = raw(s.url, "/api/state", headers={"Host": f"rebind.evil.example:{port}"})
        check(st == 403, f"a request naming another host (DNS rebinding) is refused ({st})")
        st, h, b = raw(s.url, "/doc/out/csv/t.csv", headers={"Host": f"rebind.evil.example:{port}"})
        check(st == 403, "a document read through another host name is refused")
        st, h, b = raw(s.url, "/api/state", headers={"Host": f"localhost:{port}"})
        check(st == 200, "Host localhost is accepted")
        st, h, b = raw(s.url, "/api/copy", "POST", js, {"Content-Type": "application/json; charset=utf-8", "Origin": f"http://127.0.0.1:{port}"})
        check(st == 200, f"the page's own POST (same origin, JSON) still works ({st})")
        st, h, b = raw(s.url, "/api/run", "OPTIONS", None, {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
        check(st == 403 and not any(k.lower().startswith("access-control") for k in h), "a preflight gets no CORS permission")
        # 1.3.9: the guard is asked once, before any route is looked up: every method, every path, a tool's own routes too
        got = {(m, path): raw(s.url, path, m, js if m in ("POST", "PUT") else None, {"Content-Type": "application/json", **hd})[0]
               for m in ("GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS")
               for path in ("/", "/api/state", "/api/plugin/notes", "/api/no/such/route", "/kit/gc_ui.js")
               for hd in ({"Origin": "https://evil.example"}, {"Host": f"rebind.evil.example:{port}"})}
        check(set(got.values()) == {403}, "another site or another host name is refused whatever the method and the path "
              f"(also a route nobody wrote yet) {sorted(k for k, v in got.items() if v != 403)}")
        text = (ROOT / "kit" / "gc_server.py").read_text(encoding="utf-8")
        check(text.count("self.foreign()") == 1 and "def parse_request(self):" in text and
              text.index("def parse_request(self):") < text.index("self.foreign()") < text.index("def do_GET(self):"),
              "the guard is asked in one place only: parse_request, ahead of every method")
        st, h, b = raw(s.url, "/api/state")
        check(st == 200, f"the page's own request after refused ones still works ({st})")
        st, h, b = raw(s.url, "/page/C:/Windows/win.ini")
        check(st == 400, f"/page/ with a drive letter is refused ({st})")
        st, h, b = raw(s.url, "/kit/C:x")
        check(st == 400, f"/kit/ with a drive letter is refused ({st})")
        # values passed to a launcher
        r = GS.Runner(GS.Tool(manifest, client))
        a = {"command": ["cmd", "/c", "{client}\\run.cmd", "nopause"],
             "args": {"sel": {"option": "select", "pattern": "[0-9,]+"}, "n": {"positional": True, "pattern": "[\\w&]+"},
                      "free": "--free", "pick": {"choices": ["a", "b"]}}}
        def refused(args):
            try:
                r.command(a, args)
                return False
            except ValueError:
                return True
        check(refused({"sel": "1&calc"}), "an option's pattern is checked (1&calc refused)")
        check(refused({"n": "x&calc"}), "a launcher value with a cmd character is refused even when its pattern allows it")
        check(refused({"free": "a|b"}), "a value with no rule cannot carry a cmd character")
        check(refused({"free": "a\nb"}), "a line break is refused")
        check(refused({"pick": "c"}), "choices still checked")
        cmd = r.command(a, {"sel": "1,2", "n": "ab", "free": "x y", "pick": "a"})
        check(cmd[-6:] == ["select", "1,2", "ab", "--free", "x y", "a"], f"good values pass as before ({cmd[-6:]})")
        # 1.3.7: the line a launcher is started with; cmd reads it with only the outer quotes dropped
        L = GS.cmd_line
        run = "C:\\Client (2) & Co\\run.cmd"
        check(L(["cmd", "/c", run, "nopause", "D:\\Old folder\\One"], "win32") == f'cmd /s /c ""{run}" nopause "D:\\Old folder\\One""',
              "a launcher and a value that both hold a space: one outer pair of quotes, each path in its own")
        check(L(["cmd", "/c", "C:\\A&B(2)\\run.cmd"], "win32") == 'cmd /s /c ""C:\\A&B(2)\\run.cmd""',
              "a folder with & or a bracket and no space is quoted")
        check(L(["cmd.exe", "/C", "C:\\c\\run.cmd", "-", "2,3", "Final", "x(1)"], "win32") == 'cmd.exe /s /c ""C:\\c\\run.cmd" - "2,3" Final "x(1)""',
              "a plain value is passed as it was; one with a bracket, or that cmd would split at a comma, is quoted")
        check(L(["cmd", "/c", "C:\\c\\run.cmd", "D:\\Old folder\\"], "win32").endswith('"D:\\Old folder\\\\""'),
              "a backslash at the end of a value does not swallow its quote")
        # what the runner hands to Windows is that line, not the list
        seen, real, tool = [], (GS.subprocess.Popen, GS.cmd_line), GS.Tool(manifest, client)
        tool.m["actions"]["launch"] = {"title": "Launch", "command": ["cmd", "/c", "{client}\\run it.cmd", "nopause"], "args": {"v": {"positional": True}}}

        def popen(line, **kw):
            seen.append(line)
            raise OSError("not started: a test")
        try:
            GS.subprocess.Popen, GS.cmd_line = popen, lambda c: L(c, "win32")
            GS.Runner(tool).start("launch", {"v": "a b"})
        except RuntimeError:
            pass
        finally:
            GS.subprocess.Popen, GS.cmd_line = real
        want = f'cmd /s /c ""{client}\\run it.cmd" nopause "a b""'
        check(seen == [want] and any(want in p.read_text(encoding="utf-8") for p in (tool.state_dir / "logs").glob("*_launch.log")),
              f"the runner starts a launcher with that line, and its log shows it ({seen})")
        plain = ["py", "x.py", "a b"]
        check(L(plain, "win32") is plain and L(cmd, "linux") is cmd, "a command that is not a Windows launcher stays a list")
        b2 = {"command": ["{py}", "x.py"], "args": {"free": "--free"}}
        check(r.command(a, {"free": "C:\\Users\\x\\XoL_Control (1).xlsx"})[-1].endswith("(1).xlsx"),
              "a value with ( ) passes a cmd launcher (a browser's second download, Program Files (x86))")
        check(r.command(a, {"free": "Final!"})[-1] == "Final!", "! passes a cmd launcher (no delayed expansion)")
        check(refused({"free": "50%"}), "% is refused for a cmd launcher")
        check(r.command(b2, {"free": "a&b"})[-1] == "a&b", "a value for a Python script (no cmd) may hold & (an argument list, no shell)")
    finally:
        s.stop()


def test_vendor():
    tmp = Path(tempfile.mkdtemp(prefix="gcven_"))
    try:
        d = tmp / "ui" / "kit"
        VD.vendor(d)
        check(not VD.check(d), "vendored copy checks clean")
        (d / "gc_ui.css").write_text("/* edited */", encoding="utf-8")
        bad = VD.check(d)
        check(len(bad) == 1 and "gc_ui.css" in bad[0], "a hand edit is detected")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- 1.2.2 per-row lists and lists Excel lets you type past
def test_row_options():
    from openpyxl import Workbook
    from openpyxl.worksheet.datavalidation import DataValidation
    import types
    wb = Workbook()
    ws = wb.active
    ws.title = "Cols"
    ref = wb.create_sheet("_lists")
    for i, v in enumerate(["P1", "P2"], 1):
        ref.cell(i, 1, v)
    for i, v in enumerate(["C1", "C2", "C3"], 1):
        ref.cell(i, 2, v)
    ws.append(["Raw", "Mapped", "Include"])
    for i in range(6):
        ws.append([f"r{i}", None, "Y"])
    a = DataValidation(type="list", formula1="=_lists!$A$1:$A$2", showErrorMessage=False)
    a.add("B2:B4")
    b = DataValidation(type="list", formula1="=_lists!$B$1:$B$3", showErrorMessage=False)
    b.add("B5:B7")
    c = DataValidation(type="list", formula1='"Y,N"', showErrorMessage=True)
    c.add("C2:C7")
    w = DataValidation(type="list", formula1='"Q"', showErrorMessage=True, errorStyle="warning")
    w.add("A2:A7")
    for v in (a, b, c, w):
        ws.add_data_validation(v)
    fake = types.SimpleNamespace(_dv_options=lambda wb_, ws_, f: GS.Tool._dv_options(None, wb_, ws_, f))
    m = GS.Tool.sheet_meta(fake, wb, ws, {})
    cols = {c_["name"]: c_ for c_ in m["columns"]}
    ro = cols["Mapped"].get("row_options")
    check(ro == [[2, 4, 0], [5, 7, 1]] and m["option_sets"] == [["P1", "P2"], ["C1", "C2", "C3"]], f"per-row lists: row_options and option_sets ({ro}, {m['option_sets']})")
    check(cols["Mapped"]["options"] == ["P1", "P2"], "column options = the first list (as before)")
    check(cols["Mapped"].get("free") and not cols["Include"].get("free") and cols["Raw"].get("free"), "free = Excel accepts a typed value (no alert, or a warning alert); a stop alert stays strict")
    check("row_options" not in cols["Include"], "one list for the whole column: no row_options")
    ws2 = wb.create_sheet("KV")
    ws2.append(["Setting", "Value"])
    for k in ("Version", "Collated input", "Valuation date"):
        ws2.append([k, None])
    one = DataValidation(type="list", formula1='"CSV,Parquet"', showErrorMessage=True)
    one.add("B3")
    ws2.add_data_validation(one)
    m2 = GS.Tool.sheet_meta(fake, wb, ws2, {})
    v = m2["columns"][1]
    check(v.get("row_options") == [[3, 3, 0]] and m2["option_sets"] == [["CSV", "Parquet"]], f"a list on one row only: offered on that row only ({v.get('row_options')})")
    js = (ROOT / "kit" / "gc_ui.js").read_text(encoding="utf-8")
    check("row_options" in js and "datalist" in js and "option_sets" in js, "the editor uses row_options and offers free lists as suggestions (datalist)")
    check("(c.row_options && r > 0) ? []" in js, "the editor gives rows outside every list no drop-down")


# ---------------------------------------------------------------- 1.3.0 the plugin write route
def test_write_route():
    os.environ["GC_UI_TEST"] = "1"
    tmp = Path(tempfile.mkdtemp(prefix="gcwr_"))
    client, manifest = make_fake(tmp)
    s = Srv(manifest, client)
    target = client / "02_Inputs" / "notes.json"
    try:
        st, j = s.post("/api/plugin/notes", {"mtime": None, "text": "first"})
        check(st == 200 and j["ok"] and json.loads(target.read_text())["text"] == "first" and j["saved"] == 5 and j["backup"] is None,
              f"write route: a new file is written through the plugin ({st} {j})")
        m1 = j["mtime_ts"]
        st, j = s.post("/api/plugin/notes", {"mtime": m1, "text": "bad one"})
        check(st == 422 and [p[0] for p in j["problems"]] == ["S-X1", "S-X2"] and json.loads(target.read_text())["text"] == "first",
              "a refusal (problems) = 422 with every problem; the file is untouched")
        st, j = s.post("/api/plugin/notes", {"mtime": m1, "text": "raise"})
        check(st == 422 and "raised refusal" in j["error"] and json.loads(target.read_text())["text"] == "first", "a ValueError in the plugin = a refusal too")
        check(not list(target.parent.glob("*.ui_tmp*")), "no temporary file is left after a refusal")
        st, j = s.post("/api/plugin/notes", {"mtime": m1 - 50, "text": "late"})
        check(st == 409 and "changed on disk" in j["error"] and json.loads(target.read_text())["text"] == "first", "a file changed since the page read it = 409, untouched")
        st, j = s.post("/api/plugin/notes", {"mtime": None, "text": "late"})
        check(st == 409, "the page read 'no file' but a file exists now = 409")
        st, j = s.post("/api/plugin/notes", {"mtime": m1, "text": "second"})
        bak = list((client / "02_Inputs" / "_ui_backup").glob("notes_*.json"))
        check(st == 200 and json.loads(target.read_text())["text"] == "second" and j["backup"] and len(bak) == 1 and json.loads(bak[0].read_text())["text"] == "first",
              "an existing file is backed up to _ui_backup before it is replaced")
        st, j = s.post("/api/plugin/notes", {"mtime": 1.0, "force": True, "text": "forced"})
        check(st == 200 and json.loads(target.read_text())["text"] == "forced", "force overwrites a file changed on disk")
        (client / "02_Inputs" / "~$notes.json").write_text("lock")
        st, j = s.post("/api/plugin/notes", {"text": "locked"})
        check(st == 409 and "open in Excel" in j["error"] and json.loads(target.read_text())["text"] == "forced", "a file Excel holds = 409, untouched")
        (client / "02_Inputs" / "~$notes.json").unlink()
        st, j = s.post("/api/plugin/evil", {"text": "x"})
        check(st == 400 and (client / "secret" / "x.csv").read_text() == "a,b\n1,2\n", "a route that writes outside the allowed roots is refused")
        st, j = s.post("/api/plugin/nope", {})
        check(st == 404, "an undeclared route = 404")
        st, j = s.post("/api/plugin/state", {})
        check(st == 404, "a plugin function that is not declared in WRITE_ROUTES is never called by POST")
        st, j = s.post("/api/plugin/nowrite", {})
        check(st == 500 and not (client / "02_Inputs" / "never.json").exists(), "a route that writes nothing is an error, no file appears")
        log = (client / "ui_state" / "ui_actions.log").read_text(encoding="utf-8")
        check("plugin notes: wrote 02_Inputs/notes.json" in log and "plugin notes: refused, 2 problem(s)" in log, "writes and refusals are in ui_actions.log")
        js = (ROOT / "kit" / "gc_ui.js").read_text(encoding="utf-8")
        check("e.data = j" in js, "api() hands the reply (problems) to the page with the error")
    finally:
        s.stop()
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- 1.3.1 a rename Windows refuses; notes of a save
def test_held():
    real = os.replace
    calls = {"n": 0, "fail": 0}

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] <= calls["fail"]:
            e = PermissionError(13, "Access is denied")
            e.winerror = 5
            raise e
        return real(a, b)

    tmp = Path(tempfile.mkdtemp(prefix="gcheld_"))
    try:
        t, n = tmp / "a.txt", tmp / "a.ui_tmp.txt"
        GS.os.replace = flaky
        t.write_text("old"); n.write_text("new"); calls.update(n=0, fail=2)
        r = GS.replace_held(n, t, pause=0)
        check(r == 2 and t.read_text() == "new" and not n.exists(), "a rename refused twice (WinError 5) is tried again and lands on the third try")
        t.write_text("old"); n.write_text("new"); calls.update(n=0, fail=99)
        try:
            GS.replace_held(n, t, pause=0)
            said = ""
        except RuntimeError as e:
            said = str(e)
        check("nothing was saved" in said and calls["n"] == GS.HELD_TRIES and t.read_text() == "old" and not n.exists(),
              f"every try refused: {GS.HELD_TRIES} tries, a refusal in words, the file untouched, no temporary file left")

        def other(a, b):
            raise FileNotFoundError(2, "gone")
        GS.os.replace = other
        n.write_text("new")
        try:
            GS.replace_held(n, t, pause=0)
            kind = None
        except OSError as e:
            kind = type(e).__name__
        check(kind == "FileNotFoundError", "an error that is not 'held' is not retried and not reworded")
    finally:
        GS.os.replace = real
        shutil.rmtree(tmp, ignore_errors=True)
    # through the server: the sheet save and a plugin write route, every try refused = 409, nothing written
    os.environ["GC_UI_TEST"] = "1"
    tmp = Path(tempfile.mkdtemp(prefix="gcheld2_"))
    client, manifest = make_fake(tmp)
    s = Srv(manifest, client)
    pause = GS.replace_held.__defaults__
    try:
        _, j0 = s.get("/api/sheet?id=book&sheet=Settings")
        book = GS.Tool(manifest, client).workbook("book")[1] if hasattr(GS, "Tool") else None
        before = book.read_bytes() if book else None
        GS.replace_held.__defaults__ = (GS.HELD_TRIES, 0)
        calls.update(n=0, fail=99); GS.os.replace = flaky
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j0["mtime_ts"], "edits": [{"row": 2, "col": 2, "value": "held"}]})
        check(st == 409 and "held by another program" in j.get("error", "") and (book is None or book.read_bytes() == before)
              and (book is None or not list(book.parent.glob("*.ui_tmp*"))), f"sheet save, the rename refused every time = 409 in words, the workbook untouched ({st})")
        calls.update(n=0, fail=1)
        st, j = s.post("/api/sheet/save", {"id": "book", "sheet": "Settings", "mtime": j0["mtime_ts"], "edits": [{"row": 2, "col": 2, "value": "held"}]})
        check(st == 200 and j["changed"] == 1, "sheet save, the rename refused once = saved on the second try")
        calls.update(n=0, fail=99)
        st, j = s.post("/api/plugin/notes", {"text": "held", "force": True})
        check(st == 409 and "held by another program" in j.get("error", "") and not list((client / "02_Inputs").glob("*.ui_tmp*")),
              f"plugin write route, the rename refused every time = 409, no temporary file ({st})")
    finally:
        GS.os.replace = real
        GS.replace_held.__defaults__ = pause
        s.stop()
        shutil.rmtree(tmp, ignore_errors=True)
    js = (ROOT / "kit" / "gc_ui.js").read_text(encoding="utf-8")
    # 1.3.4: both save paths (plain and Overwrite) end in done(r), which shows the notes
    check(js.count("savedNotes(r)") == 2 and js.count("await done(r)") == 2 and 'Array.isArray(r.notes)' in js,
          "the Workbook view shows a save reply's notes after both save paths")


# ---------------------------------------------------------------- 1.3.0 the browser components (Playwright; skips without)
def test_browser():
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "test_kit_browser.py")], capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    print("\n".join("    " + ln for ln in out.splitlines()[-60:]))
    check(r.returncode == 0, "browser components (sortable, status dot, thumbnail slot, editor reload and column widths)")


# ---------------------------------------------------------------- 1.2.2 one page per port
def test_port():
    import socket as so
    s = so.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    tmp = Path(tempfile.mkdtemp(prefix="gcport_"))
    client, manifest = make_fake(tmp)
    hs = []
    for _ in range(2):
        ev = threading.Event()
        threading.Thread(target=GS.serve, args=(manifest, client, port, False), kwargs={"ready": lambda h, e=ev: (hs.append(h), e.set())}, daemon=True).start()
        ev.wait(5)
    ports = [h.server_address[1] for h in hs]
    check(len(ports) == 2 and ports[0] == port and ports[1] != port, f"a second page on a busy port moves to another port ({ports})")
    check(not GS.ExclusiveServer.allow_reuse_address, "no SO_REUSEADDR (Windows would let two pages share a port)")
    for h in hs:
        h.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)


def test_half_written():
    """1.3.5: a workbook a step is saving is read again, and a page always gets an answer."""
    from openpyxl import Workbook
    tmp = Path(tempfile.mkdtemp(prefix="gcui_half_"))
    p = tmp / "book.xlsx"
    wb = Workbook()
    wb.active["A1"] = "x"
    wb.save(p)
    whole = p.read_bytes()
    p.write_bytes(whole[:len(whole) // 2])
    threading.Timer(.5, lambda: p.write_bytes(whole)).start()
    got = GS.read_workbook(p, read_only=True)
    check(got.sheetnames == ["Sheet"], "a workbook that is being saved is read once it is whole")
    got.close()
    p.write_bytes(whole[:200])
    try:
        GS.read_workbook(p)
        why = ""
    except RuntimeError as e:
        why = str(e)
    check("book.xlsx cannot be read just now" in why, f"a workbook that stays unreadable is said in plain words ({why})")
    shutil.rmtree(tmp, ignore_errors=True)
    # over HTTP: an answer, not a dropped connection
    tmp = Path(tempfile.mkdtemp(prefix="gcui_half2_"))
    client, manifest = make_fake(tmp)
    (client / "02_Inputs" / "Book.xlsx").write_bytes(b"PK half a workbook")
    ev, hs = threading.Event(), []
    threading.Thread(target=GS.serve, args=(manifest, client, 0, False), kwargs={"ready": lambda h: (hs.append(h), ev.set())}, daemon=True).start()
    ev.wait(5)
    url = f"http://127.0.0.1:{hs[0].server_address[1]}"
    r = raw(url, "/api/workbook?id=book")
    check(r[0] == 409 and b"cannot be read just now" in r[2], f"a half-written workbook over HTTP: 409 with the reason ({r[0]}, {r[2][:80]})")
    r = raw(url, "/api/plugin/half")
    check(r[0] == 409 and b"a step is saving it" in r[2], f"the same from a plugin route ({r[0]})")
    hs[0].shutdown()
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    for t in (test_tokens, test_js, test_glossary, test_server, test_guards, test_write_route, test_held, test_row_options, test_port, test_half_written, test_vendor, test_browser):
        print(f"--- {t.__name__}")
        t()
    print(f"\n{len(FAILS)} failure(s)")
    sys.exit(1 if FAILS else 0)
