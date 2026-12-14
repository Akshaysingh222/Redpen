"""End-to-end check of RedPen's main journeys in a real (headless) browser.

Usage:  python tests/e2e/journeys.py http://localhost:8000
Needs:  pip install playwright && playwright install chromium
Each journey prints PASS or FAIL; the script exits 1 if any fail.
"""
import base64, io, sys, zipfile
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
results = []

def check(name, ok, detail=""):
    results.append(ok); print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))

def fresh(p):
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width": 1280, "height": 900}); pg = ctx.new_page()
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE); pg.wait_for_function("document.getElementById('aiTag').textContent.length > 3")
    return b, ctx, pg, errs

with sync_playwright() as p:
    b, ctx, pg, errs = fresh(p)

    # 1. empty input is refused politely
    pg.click("#go"); check("empty input shows a message", "Paste the client" in pg.inner_text("#status"))

    # 2. sample request -> marked up, brief, questions
    pg.click(".env >> nth=0"); pg.wait_for_selector("#notes .note")
    check("sample request is marked up", pg.locator("#letter .m").count() > 3)
    check("brief and questions appear", pg.locator("#briefRows input").count() >= 5 and pg.locator("#qs li").count() >= 3)
    pg.wait_for_function("!document.getElementById('meta').textContent.includes('reading')", timeout=20000)

    # 3. refresh keeps the open review
    pg.reload(); pg.wait_for_selector("#notes .note", timeout=5000)
    check("refresh restores the open review", pg.locator("#letter .m").count() > 3)

    # 4. change project type
    pg.select_option("#typeSel", "app"); pg.wait_for_function("document.querySelector('#ptype') && document.getElementById('typeSel').value === 'app'")
    pg.wait_for_timeout(800)
    check("type switch changes the checklist", "app" in pg.inner_text("#versions").lower() or "App" in pg.input_value("#b-project"))
    pg.select_option("#typeSel", "website"); pg.wait_for_timeout(800)

    # 5. remove a vague note -> offer to remember
    vague = pg.locator("#notes .note.unclear", has_text="modern")
    if vague.count():
        vague.first.locator("button[data-set=remove]").click()
        check("removing a vague word offers to remember it", "Stop flagging" in pg.inner_text("#toastHost"))
        pg.click("#toastHost button:has-text('Yes')")
        check("remembered word is saved", "modern" in pg.evaluate("localStorage.getItem('redpen.rules')"))
    else:
        check("vague note 'modern' present", False, "not found")

    # 6. select words -> mark unclear
    pg.evaluate("""() => { const el = document.getElementById('letter'), w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let n; while ((n = w.nextNode())) { const i = n.data.indexOf('gallery'); if (i >= 0) { const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 7);
      getSelection().removeAllRanges(); getSelection().addRange(r); return; } } }""")
    pg.wait_for_selector(".selbar:not([hidden])", timeout=3000)
    pg.click(".selbar button.u")
    check("selected words become an Unclear note", pg.locator("#notes .note", has_text="marked by you").count() == 1)
    pg.click("#toastHost button.no") if pg.locator("#toastHost button.no").count() else None

    # 7. sample reply -> grade improves
    before = pg.inner_text("#gradeLetter")
    pg.click("#sampleReply"); pg.click("#goReply"); pg.wait_for_function("document.getElementById('replyMsg').textContent.length > 0 && !document.getElementById('replyMsg').textContent.includes('Reading')")
    check("client reply updates the brief", pg.inner_text("#gradeLetter") != before, f"{before} -> {pg.inner_text('#gradeLetter')}")

    # 8. client sign-off round trip
    pg.click("#askSign")
    if pg.locator("#signBox").is_hidden(): pg.click("#askSign")      # confirm sending with open items
    link = pg.input_value("#signOut"); check("approval link is made", "#approve=" in link)
    c2 = b.new_context(); cp = c2.new_page(); cp.goto(link)
    check("client sees the brief", cp.locator("#apvBody tr").count() >= 5)
    cp.click("#apvForm button[data-ok='1']"); check("approve needs a name", "name" in cp.inner_text("#apvMsg"))
    cp.fill("#apvName", "Riya Sharma"); cp.click("#apvForm button[data-ok='1']")
    back = cp.inner_text("#apvText").split("Open to record this: ")[1].strip(); c2.close()
    pg.goto(back); pg.wait_for_selector(".approval", timeout=5000)
    check("approval stamps the brief", "APPROVED by Riya Sharma" in pg.inner_text("#approvalStamp"))
    check("approval is in brief history", "approved by Riya Sharma" in pg.inner_text("#versions"))

    # 9. broken links are handled
    pg.goto(BASE + "/#approve=broken!!"); check("broken approval link shows a message", "broken" in pg.inner_text("#apvBody"))
    pg.goto(BASE + "/#signed=xx"); pg.wait_for_timeout(300); check("broken signed link shows a message", "broken" in pg.inner_text("#toastHost"))

    # 10. WhatsApp iPhone zip import
    pg.goto(BASE + "/"); pg.click("#again") if pg.locator("#again").is_visible() else None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z: z.writestr("_chat.txt", "[12/08/26, 7:15:02 PM] Neha Cafe: Need a logo for my cafe, minimal\n[12/08/26, 7:16:02 PM] Akshay: sure\n")
    pg.set_input_files("#chatFile", files=[{"name": "WhatsApp Chat - Neha.zip", "mimeType": "application/zip", "buffer": buf.getvalue()}])
    pg.wait_for_selector("#senders button"); pg.click("#senders button:has-text('Neha')")
    check("iPhone .zip chat import", "logo" in pg.input_value("#req"))

    # 11. screenshot and voice note -> text to check
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    pg.set_input_files("#mediaFile", files=[{"name": "shot.png", "mimeType": "image/png", "buffer": png}])
    pg.wait_for_selector("#senders button", timeout=60000); pg.click("#senders button >> nth=0")
    check("screenshot becomes checkable text", len(pg.input_value("#req")) > 10 and "Check it" in pg.inner_text("#status"))
    pg.set_input_files("#mediaFile", files=[{"name": "PTT-2026.opus", "mimeType": "", "buffer": b"OggS" + b"\0" * 400}])
    pg.wait_for_function("/heard|went wrong|couldn|AI/i.test(document.getElementById('status').textContent) && !/Listening/.test(document.getElementById('status').textContent)", timeout=60000)
    if pg.locator("#senderBox").is_visible(): pg.click("#senders button >> nth=0")
    check("voice note becomes checkable text", "heard" in pg.inner_text("#status"), pg.inner_text("#status"))

    # 11b. Word brief upload is read in code
    import zipfile as _z
    dbuf = io.BytesIO()
    with _z.ZipFile(dbuf, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Need a menu card design, A4, budget 3000</w:t></w:r></w:p></w:body></w:document>')
    pg.set_input_files("#mediaFile", files=[{"name": "brief.docx", "mimeType": "", "buffer": dbuf.getvalue()}])
    pg.wait_for_function("document.getElementById('req').value.includes('menu card')", timeout=10000)
    check("Word brief becomes checkable text", "from the document" in pg.inner_text("#status"))

    # 12. double click runs once
    calls = []; pg.on("request", lambda r: calls.append(r.url) if r.url.endswith("/api/review") else None)
    pg.dblclick("#go"); pg.wait_for_selector("#notes .note"); pg.wait_for_timeout(2500)
    check("double click sends one review (plus one AI pass)", len(calls) == 2, f"{len(calls)} calls")

    # 13. My rules page shows the learned word, undo works
    pg.goto(BASE + "/#rules"); check("learned word listed in My rules", "modern" in pg.inner_text("#igList"))
    pg.click("#igList button"); check("undo removes it", "modern" not in pg.evaluate("localStorage.getItem('redpen.rules')"))

    # 14. results page
    pg.goto(BASE + "/#results"); pg.wait_for_selector("#cases tr, #cases .case", timeout=8000)
    check("results page loads", "%" in pg.inner_text("#v-results"))

    # 15. insights page: empty state -> samples -> patterns
    c3 = b.new_context(viewport={"width": 1280, "height": 900}); ip = c3.new_page(); ip.on("pageerror", lambda e: errs.append(str(e)))
    ip.goto(BASE + "/#insights"); ip.wait_for_selector("#insSamples"); ip.click("#insSamples")
    ip.wait_for_selector("#insCopy", timeout=15000)
    check("insights show what clients leave out", "Budget" in ip.inner_text("#insBody") and "requests reviewed" in ip.inner_text("#insBody"))

    # 16. watch it run: all 8 steps end with an approved brief
    ip.goto(BASE + "/"); ip.wait_for_timeout(500); ip.click("#demoBtn")
    for _ in range(8):
        ip.wait_for_timeout(2500)
        if ip.locator("#demoBar").is_visible(): ip.click("#demoNext")
    ip.wait_for_selector("#demoBar", state="hidden", timeout=30000)
    check("watch it run ends with an approved brief", "APPROVED by Riya Sharma" in ip.inner_text("#approvalStamp"))
    c3.close()

    check("no JavaScript errors", not errs, "; ".join(errs[:3]))
    b.close()

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
