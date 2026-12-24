# התאוששות בטוחה בתהליך Provisioning

## מטרה

למנוע יצירה כפולה כאשר בקשת יצירה ל־GitHub, Neon או Render התקבלה אצל הספק אך התשובה אבדה, או כאשר תהליך האשף נעצר בין יצירת המשאב לבין שמירת המזהה שלו.

## עקרונות

1. לפני POST ליצירת משאב נשמרת רשומת פעולה עם status=intent, ספק, שם משאב וסמן התאוששות אקראי בן 128 ביט.
2. סמן ההתאוששות נשמר במצב התהליך לפני כל פעולת כתיבה. הוא מזהה את ניסיון ההקמה, אינו סוד ואינו credential.
3. אם התהליך נעצר לאחר שמירת intent, ניסיון חוזר אינו שולח POST נוסף. הוא מבצע רק קריאות GET לאיתור משאב עם אותו סמן.
4. גם תשובת HTTP 2xx עם JSON תקין תחבירית אך במבנה חסר או בלתי צפוי, תשובת GET שאינה מאפשרת התאמה אמינה, או כשל באימות שירות לאחר שהספק אישר יצירה, נחשבים לתוצאה עמומה. אין לסמן אותם ככישלון רגיל שמאפשר POST נוסף.
5. משאב מאומץ רק לאחר התאמת הסמן וגם אימות owner/organization/workspace, region, source, branch, plan ו־CI לפי הספק.
6. כאשר לא ניתן להוכיח בעלות — התהליך נעצר במצב unknown. אין מחיקה אוטומטית ואין ניסיון יצירה נוסף.

## מיקום הסמן אצל כל ספק

| ספק | מיקום הסמן | בדיקת התאוששות |
|---|---|---|
| GitHub | Repository description: `Business application \| Business Studio provisioning:<32 hex>` | GET של Repository מדויק, `private=true` ו־description תואם |
| Neon | שם ענף ברירת־המחדל: main-bs-<12 hex> | GET של רשימת ענפי הפרויקט ואימות שהענף תואם ומסומן default |
| Render | משתנה סביבה לא־סודי BUSINESS_STUDIO_PROVISIONING_ID | GET של משתני הסביבה בשירות ואימות ערך מדויק, ואז אימות Free / Frankfurt / checksPass |

ה־Neon project שומר את שם הפרויקט העסקי; רק שם ענף ברירת־המחדל משתנה כדי לשאת סמן ייחודי. חיבור האפליקציה נלקח מברירת־המחדל של הפרויקט, ולא מסתמך על שם הענף.

## מצבי פעולה

- intent: הכוונה נשמרה לפני שליחת בקשת היצירה.
- unknown: תוצאת כתיבה אינה ידועה (timeout, תשובת 5xx או תשובת JSON פגומה).
- reconciling: ניסיון חוזר שמבצע קריאות GET בלבד.
- completed: מזהה המשאב נשמר ואומת.
- failed: התקבלה שגיאה ידועה שאינה מעידה על יצירה עמומה; לאחר תיקון ניתן לנסות שוב.

## מגבלות והתנהגות ידנית

ה־API-ים אינם מספקים טרנזקציה משותפת או מפתח idempotency אחיד לכל פעולות יצירת המשאבים. לכן המימוש אינו טוען ל־exactly-once. הוא משתמש בסמנים ספקיים ובמדיניות at-most-once:

- אם הסמן נמצא והמשאב תואם — האשף משחזר את המזהה וממשיך.
- אם הסמן אינו נמצא, אינו קריא או עדיין אינו גלוי — האשף עוצר ואינו שולח POST נוסף.
- אם קיים משאב באותו שם ללא סמן תואם — הוא אינו מאומץ לפי שם בלבד.
- אם נדרש טיפול ידני, המפתח בודק את תיאור ה־Repository, ענף ברירת־המחדל ב־Neon או משתנה הסביבה ב־Render. אין למחוק או לשנות משאב לפני אימות בעלות ונתונים. לאחר הבדיקה נדרשת פעולת התאוששות מפורשת; אין מסלול אוטומטי שמסמן משאב לא ידוע כ"לא נוצר".

## פרטיות וסודות

סמן ההתאוששות אינו מכיל סוד. מצב התהליך שומר מזהי משאבים, סטטוסי פעולה וסמן בלבד. מפתחות API, DATABASE_URL, סיסמת מנהל, SECRET_KEY וערכי סודות אחרים אינם נשמרים במצב או ביומן. משתנה Render BUSINESS_STUDIO_PROVISIONING_ID הוא מזהה correlation לא־סודי בלבד. בעת התאוששות משירות Render קיים, האשף אינו מייצר מחדש או דורס את `SECRET_KEY`, את `ADMIN_PASSWORD_HASH` או סודות אינטגרציה שכבר נוצרו; סבב סודות מכוון הוא פעולה נפרדת.

## בדיקות

בדיקות המימוש משתמשות ב־mocks ומכסות:
- timeout אחרי יצירת Repository, פרויקט Neon או שירות Render, ולאחריו התאוששות באמצעות סמן תואם;
- סמן חסר או משאב לא גלוי — ללא POST חוזר;
- מניעת אימוץ של משאב לא מזוהה;
- סיווג HTTP 5xx, JSON פגום/חסר ותשובת Repository לא תקינה כמצב כתיבה עמום;
- כשל בקריאת אימות Render לאחר יצירה — נשאר unknown ואינו שולח POST נוסף;
- סירוב להתאושש משירות Render שאינו Free, Frankfurt ו־CI-gated.

הבדיקות אינן יוצרות משאבי ענן אמיתיים ואינן מאמתות חיוב או זכאות Free אצל ספק.


## מניעת Execute מקביל (Atomic Business Claim)

כל הפעלת Execute רוכשת claim בלעדי לפי **business slug** יציב לפני טעינת מצב התהליך או ביצוע Preflight/כתיבה. הנעילה מוחזקת לאורך כל ההקמה ומשתחררת בבלוק `finally` גם כאשר הפעולה נכשלת.

- ה־slug הוא מפתח הנעילה; `plan_id` ו־`workflow_id` משמשים לזיהוי תוכנית/רשומת מצב, ואינם מפתח הנעילה בפועל. המימוש מעביר את ה־slug ל־`WorkflowStateStore.claim(...)`.
- כאשר `DATABASE_URL` מוגדר: נעשה שימוש ב־PostgreSQL session-level advisory lock עם `pg_try_advisory_lock(hashtextextended(lock_key, 0))`, כאשר `lock_key` הוא business slug. החיבור מוגדר `autocommit` כדי שלא יישאר idle transaction בזמן המתנה ל־API חיצוני. אם lock תפוס, Execute נוסף נדחה ללא שינוי מצב וללא קריאה לספק.
- במצב קובצי local: נרכש OS file lock על קובץ lock פרטי תחת תיקיית runs, שנגזר ממפתח הנעילה (business slug). נעילת מערכת ההפעלה משתחררת גם כאשר התהליך מסתיים באופן לא צפוי; קובץ ה־lock עצמו אינו מכיל נתוני לקוח או סוד.
- תוכניות שונות לאותו slug נחסמות זו מול זו, גם כאשר ה־plan_id שלהן שונה. עסקים עם slug שונה אינם נחסמים.
- הכשל ברכישת claim הוא fail-closed: לא מתבצע ניסיון לטעון או לשנות workflow, ולא נשלחות בקשות יצירה.
- PostgreSQL advisory lock הוא session-scoped ואינו מבטיח Exactly-Once מול ספקי ענן. הוא מונע שני Execute מקבילים לאותו עסק באותו זמן; מנגנון create-intent וההתאוששות הספקית נשארים אחראים לתוצאות עמומות לאחר קריסה.

בדיקות regression מכסות claim מקומי בלעדי ושחרורו, advisory lock של PostgreSQL כולל busy-state ושחרור נעילה, וכן את בחירת ה־business slug כמפתח claim במקום plan_id זמני.


## Sanitizing provisioning errors before persistence

Provider exceptions are treated as untrusted text. Before an error is saved in workflow state, the workflow redacts the in-memory admin password, runtime DATABASE_URL, values assembled for Render, and environment values whose names indicate secrets, tokens, passwords, API keys, private keys, credentials, or DSNs. It also redacts recognizable Bearer credentials, PostgreSQL connection strings, and sensitive query parameters, then caps the stored message length.

This is defense-in-depth, not a guarantee that arbitrary provider error text can never contain a secret. Provider adapters should continue returning sanitized, structured error codes; raw request headers, response bodies, and secret values must never be added to audit details.


## Regression: customer-owned provider scope isolation

The workflow must not reuse developer credentials or a connection verified for a different customer. Before any provider call, all three adapters (GitHub, Neon, Render) must carry the exact current business slug as their verified customer scope. A regression test parameterizes a mismatched GitHub, Neon, or Render connection and asserts that execution fails closed before repository creation. These are mocked unit tests; they do not create provider resources or prove the configuration of live accounts.

## Regression: business-level isolation of execution claims

The execution claim is keyed by the normalized, stable business slug—not by an ephemeral plan or workflow identifier. Two plans for the same business therefore contend for the same claim, while two different business slugs can execute concurrently. The local-store regression test holds one business claim while acquiring a second business claim, then verifies both claims can be reacquired after release. This test does not contact GitHub, Neon, or Render and creates no cloud resources.


## Regression: strict Neon zero-cost attestation type

The current Execute gate accepts only the literal Python boolean `True` for
`neon_free_tier_verified`; truthy substitutes such as `1`, `"true"`,
`"verified"`, lists, and objects must fail closed before any provider write.
This is a type-safety regression only. The boolean remains a developer-supplied
manual attestation and is **not** independent evidence from Neon that the
account, organization, quota, or selected configuration is free. The wizard
must continue to label the eligibility as manually verified and must not claim
provider-verified zero cost. These tests use mocks and create no cloud resources.
