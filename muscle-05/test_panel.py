"""Isolated UI tests only. No player, skeleton, library files, network or rendered motion."""
from pathlib import Path
import unittest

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
                page.evaluate("""() => {
                    let keys=['RF','VL','VM','VI'];
                    let names=['Прямая мышца бедра','Латеральная широкая мышца',
                               'Медиальная широкая мышца','Промежуточная широкая мышца'];
                    window.changes=0;
                    window.read=createM05Panel(document.querySelector('#slot'),
                        keys.map((id,i)=>({id,name:names[i],group:'quadriceps',color:['#e38171','#dd6765','#ffa46d','#bd76b8'][i]})),
                        ()=>changes++);
                }""")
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


if __name__ == "__main__":
    unittest.main()
