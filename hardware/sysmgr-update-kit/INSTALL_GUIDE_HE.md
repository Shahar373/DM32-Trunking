<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

<div dir="rtl">

# מדריך התקנה: עדכון ה-System Manager משלב 9 לשלב 10, וחזרה

**סטטוס: המדריך לא בוצע מעולם על מכשיר.** ערכת העדכון רצה במלואה רק ב-CI של Windows, ב-PowerShell 5.1:
- מול מכשיר מדומה (FakeRadio של upstream);
- עם קבצים סינתטיים בלבד.

אין צריבה בלי אישור כתוב נפרד. Tier III, Capacity Max ו-Capacity Plus **לא אומתו**. השידור נשאר כבוי.

תקציר באנגלית: [`README.md`](README.md). תכנון ותוצאות: [`research/29a`](../../research/29a_PHASE10_1_UPGRADE_KIT.md).
תוכנית בדיקות הקבלה: [`docs/hardware-acceptance-p10.md`](../../docs/hardware-acceptance-p10.md). פרופילים, גיבוי
והעברה: [`docs/sysmgr-profile-migration.md`](../../docs/sysmgr-profile-migration.md).

## 0. נקודת המוצא ומה משתנה

המכשיר מריץ היום את ה-image המשולב של שלב 9:

| פריט | ערך |
|---|---|
| Firmware (debug link, ‏`version`) | ‏`git=4dd4e9d4` |
| קודק | ‏`dm32-049` |
| ה-image המותקן, ‏SHA-256 | ‏`af98e84331065369982bf93d9dc2cf8bb7840b61745340d26c105302a9716b9e` |

ה-image הזה הוא **יעד ה-rollback הראשי**. הקובץ שלו, `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin`, נשאר כמו
שהוא. אסור לשנות אותו, להחליף אותו או להעלות אותו לשום מקום.

ה-image של שלב 10 (`firmware git=928a40b9`) הוא אפליקציית שלב 10 עם **אותו סלוט קודק בדיוק**, שנלקח מה-image
המותקן. לא נקרא שום קובץ stock.

| אזור בזיכרון התוכנה (program flash) | בעדכון | ב-rollback |
|---|---|---|
| Bootloader, ‏0x0000..0xBFFF | **לא נכתב לעולם** | לא נכתב |
| אפליקציה, ‏0xC000..0x7A000 | נכתב מחדש: 110 סקטורים | נכתב בחזרה |
| ‏0x7A000..0xE8000 (ריק) | ‏0xFF בשני ה-images; ‏`--keep-from 0x7A000` מסרב לכל כתיבה | אותו דבר |
| סלוט הקודק, ‏0xE8000..0x100000 | **זהה בייט בבייט**; ‏`--keep-from 0x7A000` מסרב לכל כתיבה | אותו דבר |
| Data flash: כיול, הגדרות, ערוצים, פרופילים | **לא נכתב לעולם** | לא נכתב |

הסיכום:
- רק 110 סקטורי האפליקציה יכולים להשתנות.
- אם המכשיר לא מחזיק בדיוק את מה שהעדכון הוכן ממנו, הכלי מסרב **לפני הסקטור הראשון**, ושום דבר לא נכתב.

## 1. כללים

- **אין צריבה ללא אישור כתוב** (סעיף 6). ההוראה "אין לבצע צריבה נוספת ללא אישור" בתוקף.
- **לא מעלים לשום מקום** (Git, ענן, מייל, צ'אט) את הקבצים האלה. הם נשארים רק ב-`C:\dm32`:
  - ה-images עם הקודק;
  - קבצי `expected_*.bin`;
  - הגיבויים;
  - נתוני הכיול;
  - קבצי הפרופילים.
- התנאים במעבדה:
  - עובדים רק באתר המעבדה המורשה;
  - ניטור RF פועל;
  - אנטנה או dummy load מחוברים;
  - אף אחד לא לוחץ PTT.
- סוללה טעונה. כבל תכנות תקין (מומלץ FTDI FT232R).
- לא מוסיפים דגלים לפקודות. הסקריפטים מסרבים ל-`--force`, ל-`--replace-stage` ולשאר הדגלים המסוכנים.
- רק מקורות מורשים ומבודדים במעבדה, ופרופילים סינתטיים. אסור להתחבר למערכת חיה.

## 2. הכנה במחשב (Windows, ‏PowerShell 5.1)

עדכנו את עותק ה-Git, וודאו שהקבצים של שלב 9 עדיין במקומם:

```powershell
cd C:\dm32\DM32-Trunking
git pull
cd C:\dm32\DM32-Trunking\hardware\sysmgr-update-kit
Get-FileHash C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin
```

השורה האחרונה חייבת להציג `AF98E84331065369982BF93D9DC2CF8BB7840B61745340D26C105302A9716B9E`. אם היא מציגה ערך
אחר: **עוצרים**.

הורידו את חבילת שלב 10 (`dm32-rx-only-sysmgr-p10-<sha8>.zip`) ופתחו אותה. בדקו שה-image שבה הוא בדיוק מה ש-Git
אומר, ואז העתיקו אותו:

```powershell
Get-FileHash .\rfoundry_dm32_rx-only-sysmgr-p10.bin
Select-String '^image-sha256' C:\dm32\DM32-Trunking\hardware\sysmgr-kit\SYSMGR_UPDATE_MANIFEST.txt
Copy-Item .\rfoundry_dm32_rx-only-sysmgr-p10.bin C:\dm32\fw\
```

שני הערכים חייבים להיות שווים (אותיות גדולות או קטנות לא משנות). הקובץ הקובע הוא העותק ב-Git, ולא העותק שבתוך ה-zip.

## 3. בדיקה לפני: המכשיר מחזיק בדיוק את `af98e843` (קריאה בלבד)

מכשיר כבוי, כבל מחובר. מדליקים כשהכלי מבקש:

```powershell
.\Test-Dm32P10Progmem.ps1 -Port COM4 -Against sysmgr
```

חייב להופיע `RESULT: PASS program flash = sysmgr`. החליפו את `COM4` ביציאה שלכם (`..\windows-kit\Find-Dm32Port.ps1`).
אחרי הבדיקה: מכבים ומדליקים.

## 4. גיבוי הפרופילים (קריאה בלבד)

המכשיר דולק על שלב 9, הכבל מחובר:

```powershell
.\Export-Dm32Profiles.ps1 -Port COM4 -Label before-p10
```

נוצר הקובץ `C:\dm32\profiles\<זמן>-before-p10.json`, וזה הגיבוי של הפרופילים:
- הכלי שולח רק בקשות CPKV GET.
- הוא לא קורא מפתחות של מערכות.
- הוא לא כותב שום דבר.
- קובץ קיים לא נדרס לעולם.

הסקריפט גם מדפיס בדיקת תאימות לשלב 9. לפני העדכון הבדיקה צריכה להיות `SAFE`, או `SAFE WITH WARNINGS`.

## 5. הכנת image העדכון (בלי מכשיר)

```powershell
.\New-Dm32P10Image.ps1
```

הסקריפט:
- בודק את ה-SHA-256;
- גוזר את image העדכון מאפליקציית שלב 10 ומסלוט הקודק של ה-image המותקן;
- מריץ את `dm32-codec-check`;
- מוודא שרק 110 הסקטורים יכולים להשתנות;
- מתרגל על מכשיר מדומה את כל המצבים:

| תרגול | מה נבדק |
|---|---|
| a | העדכון |
| b | העדכון נקטע, ואז רץ שוב |
| c | העדכון נקטע, ואז rollback |
| d | סירובים: בלי סלוט, stock, נתונים מעל 0x7A000 |
| e | ה-rollback |
| f | ה-rollback נקטע, ואז רץ שוב |
| g | חזרה ל-stock |
| h | ה-fallback הישן `658c180f` |
| i | עדכון, rollback, עדכון |

בסוף מופיעים `[OK] …p10_codec.bin`, ה-SHA-256 שלו, ו-`update-sectors: 110 of 110 at most`. אם יש שורת `[FAIL]`,
לא נכתב שום קובץ.

## 6. ראיות ואישור כתוב

עוד על ה-image המותקן (שלב 9), שתי ראיות:

```powershell
..\windows-kit\Record-Dm32RfTest.ps1 -Port COM4
..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec -PttUe
```

כל אחת חייבת להסתיים ב-PASS:
- RF: ‏`RESULT: all 14 attempts PASS … (VHF and UHF; … firmware TX counters 0)`. זו מדידת RF **מלאה** (FULL), בלי
  `-Quick`. בדיקת ה-RF המהירה (`-Quick`, ארבעה ניסיונות) לא מתקבלת כראיה לאישור. ראו
  [`RF_QUICK_REGRESSION_HE.md`](../windows-kit/RF_QUICK_REGRESSION_HE.md);
- זמן ריצה: ‏`RESULT: all checks PASS (-Expect codec, codec=dm32-049; …)`, וצריך לקלוט שיחת DMR קונבנציונלית
  בזמן הריצה. הריצה חייבת להיות **חיה על המכשיר** (`-Port`): כלי האישור מסרב ללוג של הערכה חוזרת (`-FromLog`) וללוג
  שבו המכשיר דיווח `git=` אחר מ-`4dd4e9d4`.

**את קובץ האישור לא כותבים ב-Notepad.** משתמשים בכלי העזר, שכותב כל מפתח בשורה נפרדת, ב-ASCII עם CRLF.

הכלי לוקח את ה-SHA-256 בעצמו:
- את `image-sha256` מ-`PREP-SYSMGR-P10.txt`;
- את `rollback-image-sha256` מהמניפסט.

הכלי גם מסרב לראיה שחסרה או שאינה PASS. את `all gates GO` אתם מקלידים בעצמכם, אחרי סקירת `GO_NO_GO.md`. בשמות
הקבצים שימו את הלוגים והייצוא שלכם:

```powershell
.\New-Dm32ApprovalFile.ps1 -ApprovedBy 'Your Name' -Site 'Lab name and room' -RfMonitor 'SDR on 136-174 and 400-480 MHz' -RfLog C:\dm32\logs\<rf-test>.log -RuntimeLog C:\dm32\logs\<codec-runtime-codec>.log -ProfileExport C:\dm32\profiles\<before-p10>.json -GoNoGo 'all gates GO'
```

אם כבר יש קובץ אישור והמתקין מסרב לו, בודקים מה המתקין רואה בו:

```powershell
.\New-Dm32ApprovalFile.ps1 -Check C:\dm32\logs\FLASH-APPROVAL-P10.txt
```

הבדיקה מראה:
- את הקידוד (UTF-16 של Notepad מזוהה);
- את סוף השורות;
- שורות שהתחברו לשורה אחת;
- מפתחות חסרים;
- את סיבת הסירוב.

## 7. מוכנות (בלי מכשיר)

```powershell
.\Test-Dm32P10Ready.ps1
```

חייב להופיע `READY`. הסקריפט בודק בעצמו, סקטור אחר סקטור, את `expected_p10_progmem.bin` מול המכשיר הנוכחי:
- ה-bootloader זהה;
- מ-0x7A000 ועד הסוף (כולל סלוט הקודק) זהה;
- משתנים 110 סקטורים.

## 8. העדכון (כותב למכשיר)

רק עם אישור כתוב בתוקף, באתר המורשה, עם ניטור RF פועל. המכשיר כבוי, והכבל מחובר.

```powershell
.\Install-Dm32P10Image.ps1 -Port COM4
```

הסקריפט מציג את התנאים. כדי להמשיך מקלידים `WRITE` ואחריו 8 התווים הראשונים של ה-SHA-256 של image העדכון,
בדיוק כפי שהם מוצגים. כל הקלדה אחרת עוצרת את התהליך, ושום דבר לא נכתב.

כשהכלי מבקש, מדליקים את המכשיר. מאותו רגע לא נוגעים במכשיר, בכבל או בסוללה עד שהכלי מסיים.

| תוצאה | משמעות | מה עושים |
|---|---|---|
| `RESULT: WRITTEN` | נכתב ואומת ב-CRC | ממשיכים לסעיף 9 |
| `RESULT: NOT WRITTEN` (קוד 2) | נעצר לפני הסקטור הראשון; הזיכרון כמו שהיה | לא מנסים שוב. מריצים את סעיף 3 ומדווחים |
| `RESULT: INTERRUPTED` (קוד 3) | הכתיבה התחילה ולא הסתיימה; האפליקציה מעורבת | מכבים, **לא מדליקים רגיל**. מריצים **את אותה פקודה שוב**, או rollback חירום (סעיף 11) |

## 9. אימות אחרי העדכון

מכבים את המכשיר בכפתור, ואז מריצים בדיקת קריאה בלבד של כל 1 MB:

```powershell
.\Test-Dm32P10Progmem.ps1 -Port COM4 -Against p10
```

חייב להופיע `RESULT: PASS program flash = p10`. אחר כך מדליקים, עם ניטור RF פועל:

```powershell
.\Test-Dm32P10Runtime.ps1 -Port COM4 -Image p10 -PttUe
.\Export-Dm32Profiles.ps1 -Port COM4 -Label after-p10
Select-String '"records-sha256"' C:\dm32\profiles\*-before-p10.json, C:\dm32\profiles\*-after-p10.json
```

| בדיקה | חייבת להראות |
|---|---|
| זמן ריצה | `RESULT: PASS p10 runtime (git=928a40b9, codec=dm32-049, heap least free … B, least free stack … B, …)` |
| השוואת הפרופילים | שתי השורות של `records-sha256` זהות: כל רשומות הפרופילים (כל המערכות) לא השתנו |

אם הן שונות, משווים מערכת אחר מערכת. `N` הוא המספר שמופיע בשורה `system N` בפלט של `Export-Dm32Profiles.ps1`:

```powershell
py C:\dm32\DM32-Trunking\tools\dm32-t3-profile.py compare C:\dm32\profiles\<before-p10>.json C:\dm32\profiles\<after-p10>.json --system N
```

התוצאה חייבת להיות `RESULT: identical`. מספר של מערכת שלא קיימת נדחה (`REFUSED: no system record`).

את השוואת הפרופילים מריצים לפני שעורכים משהו. אחר כך ממשיכים לתוכנית הקבלה (`docs/hardware-acceptance-p10.md`):
- FM ו-DMR;
- שמע AMBE;
- RF חיצוני;
- טבלת ערוצים;
- שמירת פרופילים;
- שדות לא ידועים וטיוטות;
- ריבוי אתרים;
- heap ו-stack.

## 10. rollback רגיל לשלב 9 (`af98e843`)

**לפני ה-rollback** מייצאים את הפרופילים כשהמכשיר עדיין על שלב 10:

```powershell
.\Export-Dm32Profiles.ps1 -Port COM4 -Label before-rollback
```

| תוצאת הבדיקה | פירוש | מה עושים |
|---|---|---|
| `SAFE` | שלב 9 יקרא את הפרופילים כמו שלב 10 | ממשיכים |
| `SAFE WITH WARNINGS` | יש טיוטות, ערוצים "חונים" של אתר מושבת, או אתרים. שלב 9 מציג אותם אחרת, אבל לא מפעיל שום דבר ששלב 10 השאיר כבוי | קוראים את האזהרות וממשיכים עם `-AcceptProfileWarnings` |
| `HAZARD` | ערוץ של אתר מושבת נשמר כערוץ רגיל, למשל על ידי כלי PC ישן. שלב 9 היה סורק אותו | פותחים את הפרופיל בשלב 10 ושומרים (זה "מחנה" את הערוצים), מייצאים שוב, ורק אז rollback |

ואז:

```powershell
.\Restore-Dm32SysmgrBaseline.ps1 -Port COM4
.\Restore-Dm32SysmgrBaseline.ps1 -Port COM4 -AcceptProfileWarnings
```

הריצו רק את אחת משתי הפקודות: את השנייה, אם הבדיקה הסתיימה באזהרות.

כדי להמשיך מקלידים `ROLLBACK AF98E843`, כפי שהסקריפט מציג. אחר כך מכבים את המכשיר ומריצים:

```powershell
.\Test-Dm32P10Progmem.ps1 -Port COM4 -Against sysmgr
.\Test-Dm32P10Runtime.ps1 -Port COM4 -Image sysmgr
```

| בדיקה | חייבת להראות |
|---|---|
| זיכרון התוכנה | `RESULT: PASS program flash = sysmgr`: בדיוק המצב שלפני העדכון |
| זמן ריצה | `RESULT: PASS sysmgr runtime (git=4dd4e9d4, …)` |

**אחרי rollback לשלב 9:**
- לא עורכים ולא שומרים טיוטות מעורך שלב 9. הוא מציג ערכים "לא ידועים" כמספרים, ושמירה הייתה הופכת אותם לערכים אמיתיים.
- שמירה מעורך שלב 9 של פרופיל עם אתרים מוחקת את האתרים שלו.

ה-rollback עצמו לא משנה אף פרופיל: הוא לא כותב ל-data flash.

## 11. התאוששות

| מצב | פקודה |
|---|---|
| העדכון נקטע (קוד 3), המכשיר לא עולה על שלב 10, ואי אפשר לייצא פרופילים | `.\Restore-Dm32SysmgrBaseline.ps1 -Port COM4 -Emergency`, ואחריו `-Against sysmgr` |
| ה-rollback נקטע (קוד 3) | אותה פקודת rollback שוב (עם אותם דגלים) |
| `NOT WRITTEN` בגלל `--keep-from` | המכשיר לא מחזיק לא את שלב 9 ולא את שלב 10 מעל הסלוט הזה. מריצים `-Against sysmgr` ו-`-Against p10`, ומדווחים לפני כל צעד נוסף |
| שני כישלונות ברצף | עוצרים. מחליפים כבל (FTDI FT232R) |
| fallback ישן: image הקודק `658c180f` | `..\sysmgr-kit\Restore-Dm32CodecBaseline.ps1 -Port COM4` |
| חזרה ל-stock | `..\install-kit\Restore-Dm32Stock.ps1 -Port COM4` |

עם `-Emergency` בדיקת הפרופילים מדולגת, והלוג אומר זאת. אחרי rollback חירום בודקים על שלב 9 את הפרופילים שהיו בהם
אתרים מושבתים.

כל fallback ישן מותר רק לפי ה-README של הערכה שלו. בכל מצב: **לא נכנסים למצב העדכון של Baofeng, ולא משתמשים בכלי
אחר.** ה-bootloader לא נכתב אף פעם, ולכן מסלול ההפעלה (power-on) תמיד עובד.

## 12. מה נשמר, ואיפה

| קובץ | מקום | ב-Git? |
|---|---|---|
| לוגים | `C:\dm32\logs` | לא |
| אישור | `C:\dm32\logs\FLASH-APPROVAL-P10.txt` | לא |
| ייצוא פרופילים | `C:\dm32\profiles` | לא |
| images וקבצי `expected_*` | `C:\dm32\fw` | **לעולם לא** |

</div>
