"""Isolated UI tests only. No player, skeleton, library files, network or rendered motion."""
from pathlib import Path
import unittest
import itertools
import os

from playwright.sync_api import sync_playwright


class TestPanel(unittest.TestCase):
    def test_select_and_isolate(self):
        path = Path(__file__).parent
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path='/usr/bin/chromium',
                                         args=['--disable-background-networking'])
            try:
                page = browser.new_page()
                page.route("**/*",lambda r:r.abort())
                page.set_content("""<html lang="ru"><body style="font:16px sans-serif;background:#101a2b">
                                    <div id="slot"></div></body></html>""")
                page.add_style_tag(path=path/"panel.css")
                page.add_script_tag(path=path/"panel.js")
                panel = [
                    {"id":key, "name":name, "group":"quadriceps", "color":color}
                    for key, name, color in zip(("RF","VL","VM","VI"),
                        ("Прямая мышца бедра","Латеральная широкая мышца",
                         "Медиальная широкая мышца","Промежуточная широкая мышца"),
                        ("#e38171","#dd6765","#ffa46d","#bd76b8"), strict=True)]
                page.evaluate("""heads => {
                    window.changes=0;
                    window.read=createM05Panel(document.querySelector('#slot'),heads,()=>changes++,{ligamentAvailable:true});
                }""",panel)
                def select(key):
                    page.locator('#m05-'+key).click()
                    return page.evaluate("read()")
                for width in (320, 360, 390, 481, 545, 635, 820):
                    page.set_viewport_size(dict(width=width,height=800))
                    self.assertTrue(page.evaluate("""()=>[...document.querySelectorAll('button')]
                        .every(b=>b.getBoundingClientRect().right<=innerWidth &&
                         b.scrollWidth<=b.clientWidth+1)"""),width)
                expected=['RF','VL','VM','VI']
                for i in expected:
                    self.assertEqual(select('solo-'+i)['shown'],[i])
                self.assertEqual(select('toggle-RF')['shown'],['RF','VI'])
                self.assertEqual(select('vasti')['shown'],expected[1:])
                self.assertEqual(select('close')['detail'],True)
                self.assertEqual(select('off'),dict(shown=[],ligament=False,detail=True))
                self.assertTrue(page.locator('#m05-ligament').is_disabled())
                self.assertTrue(select('all')['ligament'])
                self.assertFalse(select('ligament')['ligament'])
                self.assertEqual(select('whole'),dict(shown=expected,ligament=False,detail=False))
                page.locator('#m05-solo-VM').press("Enter")
                self.assertEqual(page.evaluate("read().shown"),['VM'])
                self.assertEqual(page.evaluate("changes"),12)
            finally:
                browser.close()


    @unittest.skipUnless(os.environ.get("M05_REGISTRY"), "optional public registry file")
    def test_pinned_labels(self):
        import legend
        data = legend.registry(os.environ["M05_REGISTRY"])
        path = Path(__file__).parent
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path='/usr/bin/chromium',
                                         args=['--disable-background-networking'])
            try:
                page = browser.new_page()
                page.route("**/*",lambda r:r.abort())
                page.set_content("""<html lang="ru"><body style="font:16px sans-serif">
                                    <div id="slot"></div></body></html>""")
                page.add_style_tag(path=path/"panel.css")
                page.add_script_tag(path=path/"panel.js")
                for count in range(1,5):
                    for subset in itertools.combinations(legend.SWATCH, count):
                        panel=legend.legend(data, subset)
                        current=page.evaluate("""heads=>{
                          const slot=document.getElementById('slot');
                          slot.replaceChildren();
                          window.read=createM05Panel(slot,heads,()=>{});
                          return read();
                        }""",panel["heads"])
                        self.assertEqual(current["shown"],list(subset))
                        self.assertFalse(current["ligament"])
                        self.assertTrue(page.locator("#m05-ligament").is_disabled())
                        if set(subset)=={"VL","VM","VI"}:
                            for width in (288,312,390,437,465,473,495,540,705,730,860):
                                page.locator('#slot').evaluate("(s,w)=>s.style.width=w+'px'",width)
                                check=page.evaluate("""()=>{
                                  const box=document.getElementById('slot').getBoundingClientRect();
                                  return {
                                    fits:[...document.querySelectorAll('button')].every(b=>
                                      b.getBoundingClientRect().right<=box.right+1 &&
                                      b.scrollWidth<=b.clientWidth+1),
                                    rows:new Set([...document.querySelectorAll('.m05-head')]
                                      .map(e=>e.getBoundingClientRect().top)).size
                                  };
                                }""")
                                self.assertTrue(check["fits"],width)
                                self.assertEqual(check["rows"],3 if width<=472 else 2 if width<704 else 1,width)
                            page.locator('#slot').evaluate("s=>s.style.width=''")
                            page.locator("#m05-sides").click()
                            self.assertEqual(page.evaluate("read().shown"),["VL","VM"])
                            self.assertEqual(page.locator("#m05-toggle-VI").get_attribute("aria-pressed"),"false")
                            page.locator("#m05-close").click()
                            self.assertTrue(page.evaluate("read().detail"))
                            page.locator("#m05-whole").click()
                            self.assertFalse(page.evaluate("read().detail"))
                        else:
                            self.assertEqual(page.locator("#m05-sides").count(),0)
                        for head in panel["heads"]:
                            key=head["id"]
                            button=page.locator("#m05-toggle-"+key)
                            self.assertIn(head["name"],button.get_attribute("aria-label"))
                            page.locator("#m05-solo-"+key).click()
                            self.assertEqual(page.evaluate("read().shown"),[key])
                        page.locator("#m05-off").click()
                        self.assertEqual(page.evaluate("read().shown"),[])
                        self.assertFalse(page.evaluate("read().ligament"))
                        page.locator("#m05-all").click()
                        self.assertEqual(page.evaluate("read().shown"),list(subset))
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
