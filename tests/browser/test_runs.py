"""Play the same flows with real Chromium against SQLite and a subpath Pages build."""
import json

import pytest

from tests.browser._helpers import serve_static

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def static_site(tmp_path_factory):
    root = tmp_path_factory.mktemp("pages")
    with serve_static(root) as base:
        yield base


@pytest.fixture(scope="module")
def chromium():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture(params=["local", "static"])
def site(request, chromium, static_site, live_server, http):
    local = request.param == "local"
    base = live_server if local else static_site
    if local:
        http.post("/api/reset", json={"confirm":"RESET"}).raise_for_status()
    context = chromium.new_context()
    page = context.new_page()
    page.set_default_timeout(6500)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda dialog: dialog.accept())
    yield page, base
    context.close()
    if local:
        http.post("/api/reset", json={"confirm":"RESET"}).raise_for_status()
    assert not errors


def test_cross_tab_recovery(site):
    page, base = site
    other = page.context.new_page()
    solve = """async clean => {
      const api = await import(window.CTP.basePath + '/static/js/backend.js');
      const puzzle = {id:'recovery', pack:'p2_1', track:'fork', rating:1500};
      return (await api.commitOutcome(puzzle, {clean, elapsed_ms:1234})).state;
    }"""
    try:
        for tab in (page, other):
            tab.goto(base + "/")
            tab.evaluate("async () => { await import(window.CTP.basePath + '/static/js/backend.js') }")
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        failed = page.evaluate(solve, False)
        assert other.evaluate(solve, True)["recovery_count"] == 1
        assert page.evaluate(solve, True)["recovery_count"] == 2
        if page.evaluate("Boolean(window.CTP.staticMode)"):
            assert page.evaluate("""async stale => {
              const db = await import(window.CTP.basePath + '/static/js/database.js');
              try {
                await db.commitPrepared({expected_state: stale, puzzle_state: stale});
                return false;
              } catch (e) { return e.message.includes('another tab'); }
            }""", failed)
        else:
            assert any("/api/outcome-input?" in url for url in requests)
            assert not any("/api/training" in url for url in requests)
    finally:
        other.close()


def backup(page):
    # Use the same versioned adapter as Settings, without opening another trainer tab.
    return page.evaluate("""async () => {
      const api = await import(window.CTP.basePath + '/static/js/backend.js');
      return api.exportProgress();
    }""")


def open_board(page, url):
    page.goto(url)
    page.locator("#feedback").filter(has_text="Your move").wait_for()


def hint(page):
    page.locator("#hint-btn").click()
    page.locator("#feedback").filter(has_text="puzzle failed").wait_for()


def open_menu(page):
    if page.locator("#play-menu").is_hidden():
        page.locator("#play-menu-btn").click()


def jump(page, index):
    open_menu(page)
    page.locator("#deck-jump-input").fill(str(index))
    page.locator("#deck-jump-btn").click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    page.wait_for_function("n => document.getElementById('deck-count').textContent.startsWith(n + ' /')", arg=index)


def records(page):
    return {r["key"]:r["data"] for r in backup(page)["tables"]["collections"]}


def test_jump_resume_replay_and_restart(site):
    page, base = site
    url = base+"/play?pack=p2_1&track=mate_in_2"
    open_board(page, url)
    hint(page)
    jump(page, 110)
    hint(page)
    jump(page, 1)
    assert "Free practice" in page.locator("#run-state").text_content()
    first = records(page)["p2_1:mate_in_2"]["active"]["results"]
    assert len(first) == 2
    hint(page)
    page.goto(base+"/")
    page.locator("#continue a").first.click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    assert "111 / 150" in page.locator("#deck-count").text_content()
    assert first == records(page)["p2_1:mate_in_2"]["active"]["results"]
    open_menu(page)
    with page.expect_navigation():
        page.locator("#restart-run").click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    assert "0/150" in page.locator("#run-state").text_content()
    page.goto(base+"/review")
    page.locator("#nb-list .tr-group").first.wait_for()
    assert page.locator("#rev-stat-mistakes").inner_text() == "2"
    page.locator("[data-by='1']").click()
    page.locator("#nb-list a[href*='track=mate_in_2']").click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    assert page.locator("#deck-count").text_content() == "1 / 2"
    page.goto(base+"/review?pack=p2_1&track=mate_in_2")
    page.locator("#nb-play").click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    assert page.locator("#deck-count").text_content() == "1 / 2"


def test_pack_run_chooser_and_replay(site):
    page, base = site
    url = base+"/play?pack=p3_3&set=1"
    for number in [1,2]:
        page.goto(url)
        if number == 2:
            page.locator("#start-run").wait_for()
            assert "original score" in page.locator("#choice-parent").inner_text()
            page.locator("#start-run").click()
        page.locator("#feedback").filter(has_text="Your move").wait_for()
        for index in (1,3,2):
            if index != 1:
                jump(page,index)
            hint(page)
        runs = records(page)
        assert runs["p3_3:1"]["count"] == number
        assert runs["p3_3"]["active"]["results"]["1"] == runs["p3_3:1"]["history"][0]
    page.goto(url)
    page.locator("#free-play").click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    hint(page)
    assert records(page)["p3_3:1"]["count"] == 2
    page.goto(base+"/phase3/3")
    page.locator("#pack-run").filter(has_text="1/123").wait_for()
    page.goto(base+"/stats")
    page.click('[data-tab="1"]')
    page.click('[data-phase="4"]')
    page.locator(".tr-band summary").first.click()
    page.click('[data-history="p3_3:1"]')
    assert page.locator(".tr-history tbody tr").count() == 2
    assert len(backup(page)["tables"]["rating_history"]) == 3


def test_trial_and_reset(site):
    page,base = site
    page.goto(base+"/#trial")
    page.locator("[data-trial='2']").click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    hint(page)
    data = backup(page)["tables"]
    assert not data["puzzle_state"] and not data["rating_history"]
    assert data["collections"][0]["key"] == "trial:2"
    page.goto(base+"/#trial")
    page.locator("[data-trial='2']").filter(has_text="1/9").wait_for()
    with page.expect_navigation():
        page.locator("#reset-trial").click()
    assert not records(page)["trial:2"].get("active")


def test_indexeddb_migration_and_exchange(chromium, static_site, http):
    page = chromium.new_page()
    page.set_default_timeout(8000)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(static_site+"/data/meta.json")
    entries = http.get("/api/content/pack/p2_1").json()["entries"]
    pid = sorted([e for e in entries if e.get("track") == "fork"], key=lambda e: e.get("track_index", 0))[0]["id"]
    old = {"version":1,"tables":{"puzzle_state":[dict(puzzle_id=pid,pack="p1",track="fork",
        attempts=2,solved=1,wrong=0,last_seen_at="2026-12-01",total_time_ms=5000)],
        "attempts":[dict(id=1,puzzle_id=pid,result="missed",elapsed_ms=4000),
                    dict(id=2,puzzle_id=pid,result="solved",elapsed_ms=1000,created_at="2026-12-01")]}}
    page.evaluate("raw => localStorage.setItem('ctp.progress.v1',raw)",json.dumps(old))
    page.goto(static_site+"/review/")
    page.locator("#nb-list .tr-group").first.wait_for()
    before = backup(page)
    assert before["version"] == 2 and "attempts" not in before["tables"]
    state = before["tables"]["puzzle_state"][0]
    assert (state["first_result"],state["latest_time_ms"],state["recovery_count"]) == ("failed",1000,1)
    assert http.post("/api/import",json=before).is_success
    snapshot = http.get("/api/export").json()
    assert snapshot["tables"]["puzzle_state"] == [state]
    page.goto(static_site+"/settings/")
    page.fill("#reset-word","RESET")
    with page.expect_navigation():
        page.click("#reset-btn")
    assert not backup(page)["tables"]["puzzle_state"]
    with page.expect_navigation():
        page.set_input_files("#import-file",{"name":"backup.json","mimeType":"application/json",
            "buffer":json.dumps(snapshot).encode()})
    assert backup(page)["tables"]["puzzle_state"] == [state]
    page.close()
    http.post("/api/reset",json={"confirm":"RESET"})


def test_clean_board_recovery_and_pause(site, http):
    page, base = site
    url = base + "/play?pack=p2_1&track=mate_in_1"
    open_board(page, url)
    page.wait_for_timeout(350)
    jump(page, 2)
    jump(page, 1)
    hint(page)
    pid = backup(page)["tables"]["puzzle_state"][0]["puzzle_id"]
    assert backup(page)["tables"]["puzzle_state"][0]["first_time_ms"] >= 300
    entries = http.get("/api/content/pack/p2_1").json()["entries"]
    moves = [{"uci": u} for u in next(e for e in entries if e["id"] == pid)["moves"][1:]]
    for expected in (1,2):
        open_board(page, base+"/play?mode=mistakes")
        uci = moves[0]["uci"]
        for square in (uci[:2],uci[2:4]):
            page.locator(f'#board [data-square="{square}"]').first.click()
        page.locator("#next-btn").wait_for()
        data = backup(page)["tables"]
        state = data["puzzle_state"][0]
        assert state["recovery_count"] == expected and state["times_failed"] == 1
        assert state["status"] == "solved" and state["first_result"] == "failed"
        assert len(data["rating_history"]) == 1
    page.goto(base+"/review")
    page.locator("#nb-resolved").filter(has_text="1").wait_for()
    assert page.locator("#rev-stat-mistakes").inner_text() == "0"


def test_run_retention_reconciliation_and_pack_cycles(chromium, static_site):
    page = chromium.new_page()
    page.goto(static_site+"/")
    result = page.evaluate("""async () => {
      const {fresh, start, project, startPack} = await import(window.CTP.basePath + '/static/js/runs.js');
      const ids = ['a','b'];
      const ctx = {row:fresh('p3_2:1','Starter'), parent:fresh('p3_2','Ladder'),
        set:'1', setCount:3, ids};
      function finish(set, ms) {
        ctx.set = String(set);
        start(ctx.row, ids);
        for (const id of ids) {
          const [row,parent] = project(ctx,id,ms,ms,ms === 1 ? 'solved' : 'failed');
          ctx.row=row;
          if (parent) ctx.parent=parent;
        }
      }
      for (let i = 1; i <= 12; i++) finish(1, i === 6 ? 1 : i + 100);
      const retained = ctx.row.data;
      const first = ctx.parent.data.active.results['1'];
      finish(3,50);
      finish(2,50);
      const archived = structuredClone(ctx.parent.data);
      finish(3,50);
      if (ctx.parent.data.active) throw Error("Independent replay started a cycle");
      startPack(ctx.parent,3);
      ctx.row = fresh("p3_2:3","Set 3");
      start(ctx.row,ids);
      ctx.row.data.active.pack_run = 2;
      finish(3,50);
      start(ctx.row,ids);
      ctx.row = project(ctx,'a',123,123,'solved')[0];
      start(ctx.row,['replacement','b']);
      return {retained,first,archived,next:ctx.parent.data.active,active:ctx.row.data.active};
    }""")
    assert [r["number"] for r in result["retained"]["history"]] == [1,2,3,9,10,11,12]
    assert result["retained"]["best_per_correct_ms"] == 1
    assert result["retained"]["best_accuracy"] == 1
    assert result["first"]["elapsed_ms"] == 202
    assert result["archived"]["history"][0]["elapsed_ms"] == 402
    assert list(result["next"]["results"]) == ["3"]
    assert result["active"]["results"] == {}
    page.close()


def test_conflict_and_import_rollback(site):
    page, base = site
    open_board(page, base+"/play?pack=p3_2&set=1")
    hint(page)
    before = backup(page)
    assert len(before["tables"]["rating_history"]) == 1
    errors = page.evaluate("""async payload => {
      const {saveCollections, importProgress} = await import(window.CTP.basePath + '/static/js/backend.js');
      const messages = [];
      const row = payload.tables.collections[0];
      try { await saveCollections([{...row,revision:0}]); }
      catch (error) { messages.push(error.message); }
      payload.tables.puzzle_state = [];
      row.data.active.results = null;
      try { await importProgress(payload); }
      catch (error) { messages.push(error.message); }
      return messages;
    }""",before)
    assert len(errors) == 2 and "another tab" in errors[0]
    after = backup(page)
    assert after["tables"]["rating_history"] == before["tables"]["rating_history"]
    assert after["tables"]["puzzle_state"] == before["tables"]["puzzle_state"]


def test_solution_and_resume_unfinished(site):
    page, base = site
    url = base+"/play?pack=p2_1&track=mate_in_1"
    open_board(page,url)
    page.locator("#solution-btn").click()
    page.locator("#next-btn").wait_for()
    page.locator("#next-btn").click()
    page.locator("#play-count").filter(has_text="2 / 50").wait_for()
    page.wait_for_timeout(400)
    page.goto(base+"/")
    page.locator("#continue a").first.wait_for()
    page.locator("#continue a").first.click()
    page.locator("#play-count").filter(has_text="2 / 50").wait_for()
    assert page.locator("#s-missed").text_content() == "1"
    state = backup(page)["tables"]["puzzle_state"]
    assert len(state)==1 and state[0]["times_failed"]==1
    assert max(records(page)["p2_1:mate_in_1"]["active"]["pending"].values()) >= 300


def test_mobile_dashboard_and_launches(site):
    page, base = site
    page.set_viewport_size({"width":390, "height":844})
    for path, selector in [("/", "#trial"), ("/phase1", "[data-p1-stage]"),
                           ("/phase2", "[data-p2-track]"), ("/phase3", ".tr-path"),
                           ("/phase3/1", ".tr-band summary"),
                           ("/review", "#nb-list p"), ("/stats", "#overview .stat")]:
        page.goto(base + path)
        page.locator(selector).first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), path
    page.goto(base + "/phase3")
    page.locator(".tr-path").first.wait_for()
    assert page.locator(".tr-path").count() == 3
    assert page.locator(".tr-band").count() == 0
    page.locator(".tr-path").first.click()
    page.locator(".tr-band summary").first.wait_for()
    assert page.locator(".tr-path").count() == 0
    for suffix in ("p1_mixed","p2_1&track=all","p3_1&set=2"):
        open_board(page,base+"/play?pack="+suffix)
        assert page.locator("#board svg.cm-chessboard").first.is_visible()
        hint(page)
    rows = records(page)
    assert set(rows) == {"p1_mixed","p2_1:all","p3_1:2"}
    assert len(backup(page)["tables"]["rating_history"]) == 2


def test_skip_wrap_and_isolated_track(site):
    page,base = site
    open_board(page,base+"/play?pack=p3_2&set=1")
    jump(page,3)
    hint(page)
    page.click("#skip-btn")
    page.locator("#play-count").filter(has_text="1 / 3").wait_for()
    assert "1/3" in page.locator("#run-state").text_content()
    open_board(page,base+"/play?pack=p2_1&track=mate_in_1")
    hint(page)
    open_board(page,base+"/play?pack=p2_1&track=all")
    assert "0/1000" in page.locator("#run-state").text_content()
    rows = records(page)
    assert len(rows["p2_1:mate_in_1"]["active"]["results"]) == 1
    assert not rows["p2_1:all"]["active"]["results"]
    page.goto(base+"/")
    page.locator("[data-home-card='phase2'] [data-card-coverage]").filter(has_text="1 / 1,000").wait_for()


def test_backup_reminder_and_download(site):
    page,base = site
    page.goto(base+"/settings")
    page.evaluate("""() => localStorage.setItem('ctp.last-export:' + window.CTP.basePath,
        String(Date.now()-31*86400000))""")
    page.reload()
    page.locator("#backup-date").filter(has_text="Download a fresh copy").wait_for()
    with page.expect_download() as download:
        page.click("#export-btn")
    data = json.loads(download.value.path().read_text(encoding="utf8"))
    assert data["version"] == 2
    assert "fresh copy" not in page.locator("#backup-date").inner_text()


def test_trial_difficulty_and_stable_draw(site, http):
    page,base = site
    pools = http.get("/api/content/trial-pools").json()
    assert [p["pack"] for p in pools] == ["p1_tagged","p2_1","p3_1","p3_2"]
    drawn = set()
    for number,pool in enumerate(pools,1):
        url = base+f"/play?pack=p1_tagged&trial={number}"
        open_board(page,url)
        hint(page)
        sample = records(page)[f"trial:{number}"]["sample"]
        assert set(sample) <= set(pool["ids"])
        assert len(set(sample)) == 9
        drawn.update(sample)
        open_board(page,url)
        assert records(page)[f"trial:{number}"]["sample"] == sample
    assert len(drawn) == 36
    t = backup(page)["tables"]
    assert not t["puzzle_state"] and not t["rating_history"]


def test_manual_overall_run_and_partial_progress(site):
    page,base = site
    page.goto(base+"/phase3/2")
    page.evaluate("""async () => {
      const {saveCollections} = await import(window.CTP.basePath+'/static/js/backend.js');
      const now = new Date().toISOString();
      const h = {number:1, total:1101,solved:1000,elapsed_ms:2000000,correct_ms:1000000,
        started_at:now,completed_at:now};
      const row = {key:'p3_2',revision:0,data:{title:'Mixed Ladder',history:[h],
        count:1,lifetime_ms:0,best_accuracy:1000/1101,best_per_correct_ms:1000}};
      await saveCollections([row]);
    }""")
    page.reload()
    page.locator("#start-pack").filter(has_text="Start overall cycle 2").wait_for()
    with page.expect_navigation():
        page.click("#start-pack")
    page.locator("#pack-run").filter(has_text="Cycle 2").wait_for()
    open_board(page,base+"/play?pack=p3_2&set=1")
    hint(page)
    page.goto(base+"/phase3/2")
    page.locator("#pack-run").filter(has_text="0/123 sets finished").filter(has_text="1 in progress").wait_for()
    assert page.locator("#p3-merged-count").inner_text() == "1 / 1101 attempted"
    assert page.locator("#start-pack").count() == 0
    assert page.locator(".tr-strip b").nth(1).inner_text() == "\u2014"


def test_correct_time_and_frozen_sets(chromium, static_site):
    page = chromium.new_page()
    page.goto(static_site+"/")
    result = page.evaluate("""async () => {
      const {perCorrect,packProgress,totals} = await import(window.CTP.basePath+'/static/js/runs.js');
      const active = {results:{a:{solved:1,total:1,elapsed_ms:5000},b:{solved:0,total:1,elapsed_ms:45000}},
        pending:{c:60000}};
      const pack = {key:'p3_3',data:{count:0,active:{results:{'1':{solved:2,total:3,correct_ms:4000,elapsed_ms:6000}}}}};
      const rows = [pack,{key:'p3_3:1',data:{active}},{key:'p3_3:2',data:{active}}];
      const combined = packProgress('p3_3',rows);
      return [perCorrect(totals(active)),perCorrect(combined),combined.completed,combined.solved,
        combined.partial,perCorrect({solved:1,total:2,elapsed_ms:5000})];
    }""")
    assert result == ["5.0s","3.0s",5,3,1,"—"]
    page.close()


def test_training_navigation_and_scoped_review(site):
    page, base = site
    for query in ("p2_1&track=fork", "p2_1&track=mate_in_2", "p3_2&set=1", "p3_2&set=2"):
        open_board(page, base + "/play?pack=" + query)
        hint(page)
    page.goto(base + "/")
    page.locator(".tr-recent").wait_for()
    assert page.locator("#continue a").count() == 2
    assert page.locator(".tr-recent a").get_attribute("href").endswith("pack=p3_2&set=2")
    assert page.locator("#continue .primary").count() == 1
    assert page.locator("#journey + #continue").count() == 1
    assert page.locator("#trial").get_attribute("open") is None
    assert page.locator("#home-stat-mistakes").inner_text().startswith("4 to fix")
    page.click("[data-home-card=phase2]")
    page.locator("[data-p2-track=fork] .tr-fix").click()
    page.locator("#nb-play").wait_for()
    assert "pack=p2_1&track=fork" in page.url
    assert page.locator("#rev-stat-mistakes").inner_text() == "1"
    page.click("#nb-play")
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    assert "random=1" in page.url and "track=fork" in page.url
    assert page.locator("#play-count").inner_text() == "1 / 1"
    page.click("#play-back-link")
    page.get_by_text("Clear filter").click()
    page.locator("#rev-stat-mistakes").filter(has_text="4").wait_for()

    # These mixed puzzles have no assigned track. The derived motif must
    # select exactly the same open puzzles on the board as in the notebook.
    page.goto(base + "/phase3/2")
    page.locator(".tr-band").first.wait_for()
    assert page.locator(".tr-band").count() == 7
    page.locator(".tr-band summary").last.click()
    assert page.locator(".tr-band[open] .tr-set").count() == 3
    page.locator(".tr-fix").click()
    page.click("[data-by='1']")
    row = page.locator("#nb-list a").first
    expected = int(row.locator("span").last.inner_text().split()[0])
    assert "track=" in row.get_attribute("href")
    row.click()
    page.locator("#feedback").filter(has_text="Your move").wait_for()
    assert page.locator("#play-count").inner_text() == f"1 / {expected}"


def test_progress_views_and_theme_layout(site):
    page, base = site
    open_board(page, base + "/play?pack=p2_1&track=mate_in_2")
    hint(page)
    page.goto(base + "/")
    page.locator(".tr-shortcuts a[href$='/stats']").click()
    page.locator("#overview").wait_for()
    assert page.locator("#overview .stat").count() == 6
    page.locator("[data-home-card=phase2]").click()
    page.locator(".analytical").wait_for()
    assert page.locator("[data-p2-track]").count() == 13
    page.click("[data-phase='2']")
    page.locator(".tr-band").first.wait_for()
    assert page.locator(".tr-band").count() == 9
    page.click("[data-tab='2']")
    for sort in [1, 2, 3, 0]:
        page.click(f"[data-sort='{sort}']")
        page.locator(f"[data-sort='{sort}'][aria-pressed=true]").wait_for()
        assert "Mate in 2" in page.locator(".tr-motif").last.inner_text()
    page.click("[data-tab='3']")
    page.locator(".tr-rating").first.wait_for()
    assert page.locator(".tr-rating:not(.tr-head)").count() == 6
    page.click("[data-tab='0']")
    page.locator("#overview").wait_for()
    for theme in ("pastel", "dark", "light", "xp", "retro90s"):
        page.evaluate("theme => document.documentElement.dataset.uiTheme = theme", theme)
        for width in [390, 1024]:
            page.set_viewport_size({"width": width, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), theme
    page.locator("#overview .tr-fix").click()
    page.locator("#rev-stat-mistakes").filter(has_text="1").wait_for()
