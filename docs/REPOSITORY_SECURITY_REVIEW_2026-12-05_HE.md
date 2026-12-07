# סקירת גבולות אבטחה — Developer Provisioning Center

תאריך צילום מצב: 5 בדצמבר 2026  
מאגר: `mv89-heb/business-mvp`  
ענף בסיס שנבדק: `main` — `4ef8082ef12b2c0e98ab999348b6713e54c30578`

## ממצאים שאומתו דרך GitHub

- המאגר מוגדר כ-`public`. לכן קוד המקור, מסמכי הארכיטקטורה והיסטוריית ה-commits ניתנים לקריאה ציבורית.
- ענף `main` אינו מוגן; GitHub החזיר `protected=false` ו-`protection.enabled=false`.
- בעת הבדיקה לא היו Pull Requests פתוחים.
- ריצת GitHub Actions האחרונה שנמצאה עבור `main` היא Run #47346991331, אירוע `push`, עם תוצאה `success` עבור commit `4ef8082ef12b2c0e98ab999348b6713e54c30578`.
- מסמכי הארכיטקטורה מגדירים התקנת לקוח נפרדת: repository, deployment, database, secrets וחשבונות ספקים נפרדים. אשף המפתח מופרד מאפליקציית הלקוח.

## גבול האבטחה של האשף

בסקירת `business_app/provisioning_web.py` נמצא כי:
- מצב מקומי מוגבל ל-loopback.
- מצב מרוחק דורש סיסמה חזקה, session secret, HTTPS, Host allowlist מדויק, CSRF, session cookie עם HttpOnly/SameSite=Strict/Secure, rate limiting וכותרות אבטחה.
- מסלולי האשף ופעולות הספקים מוגנים ב-`developer_required`.
- `/healthz` חושף תשובת מוכנות מינימלית בלבד ובמצב מרוחק דורש אחסון מתמשך, מפתח הצפנת credentials ומפתח פקודות קבוע.
- הבדיקות הקיימות ב-`tests/test_provisioning_web.py` מכסות התחברות, חסימת גישה לא מורשית, Host/loopback, rate limit, CSRF/security headers, health checks ואי-החזרת tokens.

הבדיקות הן בדיקות קוד עם mocks; הן אינן מוכיחות שהשירות החי ב-Render מוגדר בפועל עם כל המשתנים, שהגישה מוגבלת ב-Cloudflare Access/VPN, או שהגדרות הדומיין והפריסה תואמות.

## פעולות ניהול שעדיין נדרשות

1. להחליט אם להפוך את המאגר ל-Private. שינוי Visibility הוא פעולת ניהול המשפיעה על נגישות הקוד, forks, integrations ו-deployments; אין לבצע אותה אוטומטית כחלק מתיקון קוד.
2. להפעיל הגנת `main` או Ruleset: לחסום force-push ומחיקה, לדרוש PR, ולדרוש את בדיקות GitHub Actions הרלוונטיות לפני מיזוג.
3. לפני חיבור credentials בעלי הרשאות כתיבה, להגן על האשף המרוחק באמצעות Cloudflare Access או VPN/MFA בנוסף לסיסמת האפליקציה.
4. לאמת ב-Render Dashboard את הגדרות השירות בפועל ואת משתני הסביבה. אין להסיק שהשירות החי מאובטח רק מקריאת הקוד או ממסמך ההתקנה.

## מגבלת האינטגרציה בבדיקה זו

חיבור GitHub הזמין כאן מאפשר קריאה של הגדרות repository/rulesets ופעולות Git רגילות, אך אינו חושף פעולת ניהול לשינוי Repository Visibility או Branch Protection/Rulesets. לכן לא שונתה הגדרת המאגר ולא הופעלה הגנת main.

## כלל בטיחות

אין לשנות Visibility, הגנות ענף, שירות Render קיים, משתני סביבה, פריסה או משאבי Neon במסגרת שינוי תיעוד זה. יש לבצע פעולות ניהול אלה בנפרד, לאחר בחינת ההשפעה על חיבורי Render ו-GitHub.
