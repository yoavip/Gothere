"""Mobile-sized Chromium smoke. REST endpoints are stubbed; no provider calls."""
import json
from pilot_page import HTML

def main():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        calls=[]
        def handler(route):
            request=route.request
            if request.method=="GET":
                route.fulfill(status=200,content_type="text/html; charset=utf-8",
                    body=HTML.replace("__NONCE__","testnonce"),
                    headers={"Content-Security-Policy":"default-src 'none'; script-src 'nonce-testnonce'; style-src 'nonce-testnonce'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
                return
            data=request.post_data_json
            calls.append((request.url,request.headers.get("authorization"),data))
            action=request.url.rsplit("/",1)[-1]
            payload={"start":{"session_id":"12345678-1234-1234-1234-123456789012","session_token":"x"*43},
                     "feedback":{"status":"stored","feedback_id":"test-id"},"revoke":{"status":"deleted"}}[action]
            route.fulfill(status=200,content_type="application/json",body=json.dumps(payload))
        page.route("http://pilot.test/**",handler)
        page.goto("http://pilot.test/pilot")
        page.locator("#invite").fill("y"*43)
        page.locator("#consent").check()
        page.locator("#start button").click()
        page.wait_for_function("document.querySelector('#sid').value.length===36")
        page.locator("#rating").select_option("4")
        page.locator("#comment").fill("בדיקה")
        page.locator("#send button").click()
        assert "לאשר" in page.locator("#status").inner_text()
        assert len(calls)==1
        page.locator("#approved").check()
        page.locator("#send button").click()
        page.wait_for_function("document.querySelector('#status').textContent.includes('test-id')")
        assert calls[-1][1]=="Bearer "+"x"*43
        assert calls[-1][2]["approved"] is True
        assert "token" not in calls[-1][2]
        assert page.evaluate("localStorage.length + sessionStorage.length")==0
        page.on("dialog",lambda dialog:dialog.accept())
        page.locator("#revoke").click()
        page.wait_for_function("document.querySelector('#status').textContent.includes('נמחקו')")
        assert page.locator("#key").input_value()==""
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        print("Mobile browser smoke PASS: consent, start, comment approval, feedback, header-only token, no browser storage, revoke, 390px no overflow. Simulated REST.")
        browser.close()

if __name__=="__main__":
    main()
