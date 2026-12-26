# gc-ui-kit changelog

Older entries (1.0.x - 1.2.2) are the "Manifest schema notes" in README.md. Each tool re-vendors on its own release
cycle (`py tools/vendor.py <tool>/ui/kit`, then set the manifest's `kit_build` to the new number).

## 1.3.9 (2026-12-26, the own-page guard in one place)

Patch: no manifest key and no route change. A tool gains it at its next re-vendor.

- **The own-page guard is asked once, for every request.** `Handler.foreign()` (UI_STANDARD server rules, "Own page
  only") was called at the top of `do_GET` and `do_POST`, and again by each route a tool's plug-in puts around them: a
  route added without the call would have answered another site. It is now asked in `Handler.parse_request`, before
  the method of the request is looked up: every method and every path, a plug-in's routes too. A refused request is
  answered 403 and its connection is closed. Nothing that was answered before is refused now; a method the server does
  not have (PUT, DELETE, HEAD) from another site gets 403 where it got 501.
- A plug-in that still calls `self.foreign()` in its own routes keeps working; the call can go.

## 1.3.8 (2026-12-26, Merit page gaps)

Patch: no manifest key and no route change. A tool gains it at its next re-vendor.

- **PowerPoint files open from the page.** `POST /api/open` refused `.pptx`.
- **The Workbook view says when a sheet goes on.** It reads the first `max_rows` rows of a sheet; the filled rows below
  them were left out without a word. The sheet's answer now carries `beyond` (how many) and `last_read` (the row), and the
  view shows a notice above the page buttons.

## 1.3.7 (2026-12-24, launchers in folders with a space, a bracket or &)

Patch: no manifest key and no route change. A tool gains it at its next re-vendor.

- **A launcher starts whatever its folder is called.** An action whose command is `cmd /c <launcher> ...` failed with "is
  not recognized as an internal or external command" when the tool's folder had a space and a value passed to the
  launcher (a folder, a label, a report name) had one too, and with any value or none when the folder's name had a bracket
  and no space, or `&`. `cmd /c` drops the first and the last quote of its command line in those cases. The server now
  writes the line itself (`cmd_line`): `cmd /s /c "..."`, where only the outer pair is dropped. The run's log shows
  the line as it was started.
- **A value with a comma, `;` or `=` reaches the launcher whole.** Without quotes cmd splits it: a label `a,YES` arrived as
  the label `a` and the answer `YES`. A launcher that reads its line with `%*` now sees such a value in quotes
  (`select "2,3"`).

## 1.3.6 (2026-12-23, Merit page warnings and navigation; UI_STANDARD UI-0.7)

Patch: no manifest key and no route change. A tool gains the first three at its next re-vendor; the index lines need one
call.

- **A card the user closes stays closed.** `setStatus("flag" | "stop")` opened the card on every state poll, so a card
  closed by the user was open again within three seconds. A card still opens by itself when its status becomes FLAG or
  STOP; once the user has closed it, it opens again only for something graver than when it was closed (a STOP after a
  FLAG), or for a FLAG or STOP after it had been fine. Kept for the browser tab (sessionStorage), a reload included. Two
  statuses set in one redraw count as the last one. `aria-expanded` now follows every way a card opens.
- **`GC.goTo(node)`**: scroll to a card or section and hold the place for 7 seconds while cards above it load or open, or
  until the user scrolls (by any means), clicks or presses a key. The search palette uses it.
- **The row count under a workbook tab** no longer ends in "nullnull" when all its rows fit on one page.
- **The index lists the cards of a section.** `sh.navCards({go, mirror})`, called once the cards are built, gives each
  section of the index a button that unfolds its cards, each with its status. Folded at first; what the user unfolds is
  remembered. `go(id)` opens a card; `mirror` names the classes by which the page hides a card. `card.status` and
  `card.statusText` hold what was last set.

## 1.3.5 (2026-12-22, Merit page interface enhancements)

Patch: no manifest key and no route change.

- **The running time of a run counts in local time.** The server writes local times and the page took the present moment
  in UTC, so in Dubai a run showed "running 0 s" for its first four hours. `fmtDur` now compares local with local.
- **A page that reads a workbook while a step saves it gets an answer.** The server raised on the half-written file and
  dropped the connection; it now reads again for about 2 seconds, then answers 409 with the reason (`read_workbook`).
- `UI_STANDARD.md` UI-0.6: a page may show the headline figures its tool has already written (D-UI5 amended).

## 1.3.4 (2026-12-19, Merit page audit fixes)

Patch: no manifest key and no route change; a plugin without `check_save` sees no change.

- **The Workbook view saves to the sheet that is shown.** Two quick tab clicks ask for two sheets and the answers can
  come back in any order: only the answer to the last request is shown, it carries its sheet's name, and Save writes
  there. Save and Add row wait until the sheet has loaded. A save that ends after the user moved to another sheet
  leaves that sheet and its typed edits alone. The edits leave the page's lists when the save is sent, so a tab click
  during the save does not offer to discard them or carry them onto the other sheet; a failed save puts them back.
- **A plugin may refuse a save.** `check_save(wid, sheet, rows)` (rows = `[(row number, {column: value after the edit},
  {columns edited})]`) returns messages; when it returns any, nothing is written and the page shows "Not saved. ...".
- **The theme button names the theme it switches to** from the first paint (it read "Dark theme" on a dark page).

## 1.3.3 (2026-12-15, Merit page usability test; UI_STANDARD UI-0.5)

Patch: no manifest key and no route change; a page that does not pass the new option sees no change.

- **A run button waits for its prerequisites.** `GC.runButton(action, {blocked})`: `blocked` is a function the page
  gives, read on every state poll; when it returns a reason (for example "Freeze a baseline first") the button is
  disabled, the reason is its tooltip and `aria-description`, and a click (should one reach it) shows the reason and
  starts nothing. A function that throws does not block. `button.refresh()` re-reads it at once.
- Test: `tests/js_runbutton.js` parts 4 and 5.

## 1.3.2 (2026-12-02, Merit v12 security review; UI_STANDARD UI-0.4)

Patch: no manifest key and no route changes; a tool that re-vendors needs no change of its own, as long as its page
talks to its server through `GC.api` (JSON) from the page the server serves.

Found by an independent security review of the Merit page (2 Dec 2026; confirmed on a synthetic copy): any website open
in the same browser could drive the server - a `text/plain` POST needs no preflight and was read as JSON; `Origin: null`
(a sandboxed frame on any site) was granted CORS read access; no Host check (DNS rebinding); an `option` argument's
pattern was never checked, so a value such as `1&calc` reached `cmd /c`.

- **Another site cannot use the server.** `Handler.foreign()`: Host must be 127.0.0.1 / localhost / ::1; an Origin,
  when sent, must be this page (http, local host, this port); `null` is refused. Refused requests get 403 and a line in
  `ui_actions.log`. Every `Access-Control-Allow-*` header is gone; OPTIONS answers 403.
- **A POST must be `application/json`** (415 otherwise): the content type another site cannot send without a preflight.
- **Launcher values are checked.** Every value is checked against its declared `choices` / `pattern` whatever its kind
  (`option` and plain-string arguments were not); a line break is refused; for a command run through cmd.exe (`cmd`,
  `.cmd`, `.bat`) a value holding `& | < > ^ % "` is refused (`( )` and `!` pass: the launchers read values quoted and use no delayed expansion, and a file named `Control (1).xlsx` is common). Python commands (argument lists, no shell) are
  unchanged.
- **Static routes stay in their folders.** `/page/` and `/kit/` refuse a drive letter (`C:/...`) and a path that
  resolves outside the folder.
- Not changed (recorded): plugin write routes still treat a missing `mtime` as "no check"; with the guards above only
  the page itself can reach them. The stray `--help/` folder at the repository root is left for the owner.
- Tests: `test_guards` (17 checks: cross-site POST, text/plain, Origin null read and write, other local port, DNS
  rebinding on /api and /doc, the page's own POST, preflight, drive letters, launcher values).

## 1.3.1 (2026-12-01, Merit TPA_RULES 168.5; owner 1 Dec 2026)

Patch: no manifest key and no route changes; a tool that re-vendors needs no change of its own.

- **A save Windows refuses for a moment is tried again.** The sheet save and every plugin write route swap the new
  file in through `replace_held`: when the rename is refused because another reader holds the workbook at that instant
  (WinError 5 / 32: a second view following the file, a preview pane, a scan), it is tried 5 times with a growing pause.
  If every try is refused, nothing is written, the temporary file is removed and the page gets a 409 that says so
  ("... is held by another program ...: nothing was saved after 5 tries. Save again"). Before, the first refusal was an
  error 500 with a Python message. (Merit's guided view has retried from the page since v11.1.0; the kit's own
  Workbook view had not.)
- **The Workbook view shows a save's notes.** A save reply may carry `notes` (a list of sentences; a tool's save wrapper
  adds them, e.g. "2 drop-down list(s) could not be written back"). The editor shows them in its message area after
  the save ("Saved. ..."), until the next load. A reply without `notes` behaves as before.

## 1.3.0 (2026-11-15, Merit v10.5.0 / report builder milestone 2)

Minor bump: a new server route and a new plugin hook (no change to an existing manifest key; a tool that does not use
the new pieces behaves exactly as on 1.2.2).

- **Plugin write route** `POST /api/plugin/<name>`: a plugin declares `WRITE_ROUTES = {name: "relative path"}` and
  defines `post_<name>(tool, body, out_path) -> dict`. The plugin validates and writes the whole new file at `out_path`
  (a temporary file beside the target); the kit applies the rules of every write (UI_STANDARD §2.4): inside the allowed
  roots; refused (409) while Excel holds the file; refused (409) when the file changed on disk since the page read it
  (`mtime` in the body; `force` overrides), including "the page saw no file and one exists now"; a timestamped backup in
  `_ui_backup` (last 10 kept); the new file swapped in by one rename; audited in `ui_actions.log`. A refusal
  (`{"problems": [[code, message], ...]}`, `Refused`, or a `ValueError`) = 422 with every problem and nothing written.
  A function that is not declared in WRITE_ROUTES is never reached by POST. `api()` now gives the reply to the page as
  `error.data` (the problems).
- **`GC.sortable(opts)`**: an ordered list; drag a row (HTML5 drag and drop), or its ▲ / ▼ buttons (Tab to them; Enter /
  Space), or Alt+↑ / Alt+↓ on a focused row. Pinned rows (`item.pinned`) have no buttons, are not draggable, are never a
  drop target and cannot be removed: a move re-orders the free rows among the free positions only, so every pinned row
  keeps its index. `visible(item)` filters rows (▲ / ▼ step over hidden rows), `removable` adds ✕, `onChange(items, ev)`.
- **`GC.statusDot(status, reasons, label)`**: the fitness-of-data dot with the UI_STANDARD §6 colours: ok = Usable,
  flag = Caveats, stop = No data, none = Not assessed (grey); the reasons are the tooltip (one per line) and the
  screen-reader label. `GC.DOT` holds the words.
- **`GC.thumbSlot(src, alt)`**: a 16:9 thumbnail slot; without `src` an empty dashed placeholder ("no preview").
- **Editor, Merit 0BO (1)**: a workbook that does not exist yet (or a read error) keeps the toolbar and a Reload button
  beside the banner (before: the whole editor was replaced by the banner, only F5 recovered). New `editor.watch(ws)`:
  the page's poller passes the workbook's `{exists, mtime}` from `/api/state`; an editor that has been read reloads its
  body by itself when the file appears, disappears or its modified time changes; with unsaved edits it keeps them and
  shows "changed on disk - Reload" instead.
- **Editor, Merit 0BO (2)**: drag a header's right edge to resize the column; double-click the edge = fit the column to
  its content; widths kept per workbook x sheet in localStorage (`gc.colw.<workbook>.<sheet>`; reads and writes guarded,
  invalid values ignored; storage blocked or empty = the default widths, resizing still works for the page's life). A
  column named Note / Notes wraps; its editable cells are text areas.
- Tests: `tests/test_kit.py` (write route: new file, refusal with every problem, ValueError, conflict, "no file seen",
  backup, force, Excel lock, outside the roots, undeclared route, a route that writes nothing, the audit log) and the
  new `tests/test_kit_browser.py` (Playwright + Chrome, skips without): the sortable list by drag, buttons, keyboard and
  filter with pinned rows held; the dot; the slot; the editor's reload cases; widths by drag, across a reload, fit,
  storage blocked, the Note column.

- Run and Stop buttons a page re-renders away drop their listener (a page that redraws a card on every poll no longer accumulates them).
- Housekeeping: the committed `__pycache__` files are untracked (`.gitignore`).

### What the other tools gain at their next re-vendor (not re-vendored in this release)

- **Treaty workbench / TSM** (vendors 1.2.0): the editor fixes - Reload beside a missing-file banner, resizable and
  remembered column widths, the wrapping Note column - with no page change; `editor.watch()` once its page passes the
  workbook state from its poller (a one-line change); the 1.2.1 / 1.2.2 fixes it does not have yet (runButton awaits its
  dialog; per-row lists; one page per port). Checked here: its `tests/test_ui.py` passes on a copy re-vendored to 1.3.0
  with `kit_build` set to 1.3.0 (the one expected change).
- **XoL pricing tool** (vendors 1.1.1): the same editor fixes and everything since 1.1.1 (see README); not checked
  here (the xolpricing repository was not attached to this session).
