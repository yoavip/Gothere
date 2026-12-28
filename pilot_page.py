"""Same-origin mobile feedback form; credentials held in the current document only."""
import secrets
import os
from starlette.responses import HTMLResponse

HTML = """<!doctype html>
<html lang="he" dir="rtl"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>משוב לפיילוט יאללה</title>
<style nonce="__NONCE__">
:root{font-family:system-ui,sans-serif;color:#142922;background:#f0f5f2;color-scheme:light}
*{box-sizing:border-box}body{margin:0;padding:24px 16px}main{max-width:540px;margin:auto}
h1{font-size:1.8rem;margin:0 0 6px}h2{font-size:1.15rem;margin:0 0 14px}
p{line-height:1.55}section{background:#fff;border:1px solid #cfded7;border-radius:16px;padding:20px;margin:16px 0}
label{display:block;font-weight:600;margin:16px 0 6px}input:not([type=checkbox]),select,textarea{font:inherit;display:block;width:100%;min-height:44px;border:1px solid #899d93;border-radius:8px;padding:10px;background:white;color:inherit}
input[type=checkbox]{width:20px;height:20px;margin:0;flex-shrink:0}label.check{display:flex;gap:8px;align-items:start;font-weight:400;line-height:1.5}
button{width:100%;min-height:46px;border:0;border-radius:10px;background:#176244;color:white;font:inherit;font-weight:650;margin:16px 0 0;padding:10px;cursor:pointer}
button.secondary{background:white;color:#17573f;border:1px solid #17573f}button.danger{background:white;color:#9b2c25;border:1px solid #9b2c25}button:disabled{opacity:.6;cursor:wait}
small{display:block;line-height:1.5;color:#41574c}#status{padding:14px;border-radius:10px;background:#dceee3;min-height:50px;overflow-wrap:anywhere}
[hidden]{display:none!important}
</style></head><body><main>
<h1>יאללה — משוב לפיילוט</h1>
<p>עזור לנו לשפר את שירות הנסיעות.</p>
<p id="status" role="status" aria-live="polite">אפשר לפתוח סשן פיילוט או להתחבר לסשן קיים.</p>
<section id="enroll"><h2>הצטרפות</h2>
<p>אנחנו שומרים מזהה אקראי, משובים ומדדי פעילות מצומצמים למשך תקופת הסשן (עד 30 יום). ניתן למחוק את הנתונים בכל עת. אין לשלוח פרטי זיהוי, מיקום מדויק, מידע רגיש או תמלילי שיחות.</p>
<form id="start">
<label for="invite">קוד הזמנה</label><input type="password" id="invite" autocomplete="off" required maxlength="128">
<label class="check"><input type="checkbox" id="consent" required> אני מסכים להשתתף בפיילוט ולשמירת הנתונים שתוארו.</label>
<button>התחל סשן</button>
</form>
</section>
<section id="session"><h2>פרטי סשן</h2>
<p><small>לא לשתף את המפתח בצ׳אט. אם תרצה לחזור לסשן לאחר סגירת הדף, שמור את המזהה והמפתח במקום פרטי ומאובטח. הדף לא שומר אותם בדפדפן.</small></p>
<label for="sid">מזהה סשן</label><input id="sid" dir="ltr" autocomplete="off" maxlength="36">
<label for="key">מפתח סשן</label><input id="key" type="password" dir="ltr" autocomplete="off" maxlength="43">
</section>
<section id="feedback"><h2>שליחת משוב</h2>
<form id="send">
<label for="rating">דירוג</label><select id="rating" required><option value="">בחר דירוג</option><option value="5">5 — מצוין</option><option value="4">4 — טוב</option><option value="3">3 — סביר</option><option value="2">2 — לא טוב</option><option value="1">1 — גרוע</option></select>
<label for="category">סוג משוב</label><select id="category"><option value="accuracy">דיוק המידע</option><option value="routing">תכנון מסלול</option><option value="usability">נוחות השימוש</option><option value="other">אחר</option></select>
<label for="outcome">תוצאת הנסיעה</label><select id="outcome"><option value="unknown">לא ידוע / לא רלוונטי</option><option value="arrived">הגעתי ליעד</option><option value="missed">פספסתי נסיעה או החלפה</option><option value="abandoned">ויתרתי על המסלול</option></select>
<label for="event">מזהה אירוע (אופציונלי)</label><input id="event" dir="ltr" autocomplete="off" maxlength="36" placeholder="event_id">
<label for="comment">הערה (אופציונלי)</label><textarea id="comment" maxlength="1000" rows="3" placeholder="מה עבד ומה כדאי לשפר? בלי מידע אישי."></textarea>
<label class="check"><input type="checkbox" id="approved"> אני מאשר לשלוח את נוסח ההערה.</label>
<button>שלח משוב</button></form>
<button class="danger" type="button" id="revoke">מחיקת הסשן והמשובים</button>
</section></main>
<script nonce="__NONCE__">
"use strict";
const $=id=>document.getElementById(id);
const say=s=>{$("status").textContent=s};
let busy=false;
async function call(action,token,body){
 if(!token)throw new Error("auth");
 const response=await fetch("/api/v1/pilot/"+action,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+token},body:JSON.stringify(body),cache:"no-store",credentials:"omit"});
 if(!response.ok)throw new Error("http"+response.status);
 return await response.json();
}
async function run(task){
 if(busy)return;
 busy=true;document.querySelectorAll("button").forEach(b=>b.disabled=true);
 try{await task()}catch(e){
 const messages={auth:"הזן מפתח תקף.",http401:"הגישה לא אושרה. בדוק את המפתח או שהפיילוט פעיל.",http400:"בדוק את השדות, ההסכמה ומזהה האירוע.",http503:"השירות לא זמין כרגע. המשוב לא אושר כשמור."};
 say(messages[e.message]||"לא התקבל אישור מהשרת. נסה שוב מאוחר יותר.");
 }finally{busy=false;document.querySelectorAll("button").forEach(b=>b.disabled=false)}
}
$("start").addEventListener("submit",e=>{e.preventDefault();run(async()=>{
 if(!$("consent").checked){say("נדרשת הסכמה.");return}
 const result=await call("start",$("invite").value,{consent:true});
 $("sid").value=result.session_id;$("key").value=result.session_token;$("invite").value="";
 say("הסשן נפתח. שמור את פרטי הסשן במקום בטוח לפני סגירת הדף.");
})});
$("send").addEventListener("submit",e=>{e.preventDefault();run(async()=>{
 const comment=$("comment").value.trim();
 if(comment&&!$("approved").checked){say("יש לאשר את ההערה לפני שליחתה.");return}
 const data={session_id:$("sid").value.trim(),rating:Number($("rating").value),category:$("category").value,outcome:$("outcome").value};
 if($("event").value.trim())data.event_id=$("event").value.trim();
 if(comment){data.comment=comment;data.approved=true}
 const result=await call("feedback",$("key").value,data);
 if(result.status!=="stored")throw new Error("unexpected");
 say("תודה! המשוב נשמר. מזהה: "+result.feedback_id);
 $("comment").value="";$("approved").checked=false;
})});
$("revoke").addEventListener("click",()=>{if(confirm("למחוק את הסשן וכל המשובים והאירועים שלו?"))run(async()=>{
 const result=await call("revoke",$("key").value,{session_id:$("sid").value.trim()});
 if(result.status!=="deleted")throw new Error("unexpected");
 $("sid").value="";$("key").value="";$("event").value="";$("comment").value="";$("approved").checked=false;
 say("הסשן והמשובים נמחקו.");
})});
</script></body></html>"""

async def page(request):
    nonce=secrets.token_urlsafe(24)
    active=os.getenv("PILOT_ENABLED") == "1"
    # A disabled pilot must not invite users to submit credentials.
    body=HTML.replace("__NONCE__",nonce) if active else "<!doctype html><html lang=he dir=rtl><meta charset=utf-8><title>יאללה</title><h1>הפיילוט עדיין אינו פתוח</h1></html>"
    return HTMLResponse(body,status_code=200 if active else 503,headers={
        "Cache-Control":"no-store",
        "X-Content-Type-Options":"nosniff",
        "Referrer-Policy":"no-referrer",
        "Content-Security-Policy":f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    })
