# Evidence and acceptance — Epic #49
## Timeline (Asia/Jerusalem, 25 December 2026)
09:49 — prior conversation title timestamp; user was driving near Kadoorie and asking about 442.
10:17 — voice call start marker.
10:20 — call time marker, user reports already at Beit Keshet junction.
10:27 — call time marker at retrospective.
10:37 — written follow-up.
These are context markers, not exact per-message timestamps. Reported work durations 64,47,29,4,63,4,13 seconds (224 seconds total) are assistant claims, not independently measured telemetry. User estimated 1–2 minutes to initial answer. 10:26 is a stated bus ETA, not observed arrival. Raw tool results and exact per-message timestamps unavailable in current context. Recover from logs under #54; do not fabricate.
## Relevant verbatim excerpts (not full transcript; unrelated family conversation omitted)
User: "אני צריך ל נסוע מהצומת בית קשת בחוץ ,מקפיצים אותי לצומת ,אני צריך ל נסוע ליוד פת"
User: "מתי עובר האוטובוס ,ומה המסלול"
User: "לא. לא, לא מקפיצים אותי לגולני"
User: "עשר עשרים ושש, זה בסדר . רק תגיד, איך נוסעים"
Assistant: "אתה עולה על ארבע ארבע שתיים לכיוון טבריה, במסעף בית קשת, בעשר עשרים ושש, ונוסע לגולני. משם בעשר ארבעים ותשע קו עשרים ושמונה לסכנין"
User: "לא לא נוסע לסכנין ,לא נוסע לסכנין, התבלבלת לגמרי"
User: "עכשיו בשקט ,תן לי את המסלול , הא- אני כבר במסעף  של בית קשת"
Assistant: "תעמוד בתחנה לכיוון גולני וטבריה, מספר חמש שתיים שלוש תשע חמש. בעשר עשרים ושש, קו ארבע ארבע שתיים עד צומת גבעת אבני. באחת עשרה וחמש, קו ארבע שלוש אפס לכיוון חיפה, עד צומת ביר אל־מכסור; הגעה באחת עשרה עשרים ושתיים. משם באחת עשרה חמישים ושבע, קו חמישים ושש לצומת יודפת; הגעה בשתים עשרה ושלוש עשרה."
User: "יפה, וההחלפה, אפשר במקום ביר אל מכסור להחליף באִבְתַח אֵל?"
User: "מעניין. אבל אם אני... את ארבע מאות שלושים לא עוצר ביפתחאל? אתה בטוח"
Assistant: "ברשימת שלושים ואחת התחנות של ארבע שלוש אפס לכיוון חיפה, לפי נתוני משרד התחבורה, מחלף המוביל הוא תחנה עשרים ושתיים וצומת ביר אל־מכסור היא עשרים ושלוש."
User: "ובביר אל-מכסור צריך אה ... לחצות את הכביש בעצם, לא"
Assistant: "לא הצלחתי לאמת מעבר הולכי רגל בטוח ביניהן. אז עדיף לשנות: תרד מארבע שלוש אפס במחלף המוביל באחת עשרה ועשרים, ובאותה תחנה תעלה על חמישים ושמונה באחת עשרה חמישים ושבע לצומת יודפת. ההגעה בשתים עשרה עשרים ושלוש"
User: "נשמע הרבה יותר טוב באמת"
User: "דקה, שתיים, לתת תשובה ראשונית אפילו"
User: "חדה ומדויקת מתי מגיע האוטובוס לכיוון צ פון .מ תי אני צריך להיות בתח נה"
User: "חשוב לך להגיע הכי מוק דם שא פשר" / "אפשר לקחת את הזמן ולעשות החלפות יותר נוחות . ובטוחות גם"
## Vision
יאללה מנהל נסיעה יחד עם הנוסע: מידע דחוף ראשון, מסלול בסיסי מהיר, חלופות ומחיר בדקות, בירור העדפות, אופטימיזציה וליווי דינמי. בטיחות פיזית אינה נתונה למשא ומתן; נוחות ואמינות נמדדות בנפרד. 
## Acceptance matrix
- #50: actionable first boarding <=15s and first complete candidate <=30s (proposed targets); record actual end-to-end times; verify first leg has feasible onward route.
- #51: same stop IDs or verified pedestrian path; unknown safety explicitly flagged; never recommend unsafe crossing.
- #52: candidate diversity and provider provenance; benchmark latency before/after.
- #53: 12 branches from retrospective, frozen replay and live tests separately; include missed bus, no live data, no Sakhnin, fastest, comfort, fewer transfers; check consistency and report Pass/Fail/Unknown.
- #54: retrieve original transcript and raw calls/results and timestamp evidence, with privacy safeguards; no invented data.
- #55: update canonical vision and agent instructions, compare behavior before/after.
## Evidence limitations
The stated routes and times are historical assistant outputs, not independently verified transit facts. Full original transcript and exact telemetry remain outstanding. No tests executed here. See docs/qa/2026-12-25-beit-keshet-yodfat.md.
