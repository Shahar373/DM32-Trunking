<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

<div dir="rtl">

# מדריך התקנה: שדרוג ל-System Manager (RX בלבד) עם קודק NRF-049

**סטטוס: המדריך לא בוצע מעולם על מכשיר.** כל השלבים נבדקו רק במחשב, על מכשיר מדומה (emulated) של upstream, עם
ה-images האמיתיים וקודק סינתטי. **בדיקת ה-RF החיצונית לא בוצעה (NOT RUN)**, והיא עדיין תנאי מוקדם לשדרוג: בלעדיה
סקריפט השדרוג מסרב לרוץ. Tier III, Capacity Max ו-Capacity Plus **לא אומתו**.

**עדכון (שלב 10):** השדרוג הזה בוצע. המכשיר מריץ את `af98e843` (דיווח הבעלים). מדריך השימוש בעברית: [`docs/SYSMGR_USER_GUIDE_HE.md`](../../docs/SYSMGR_USER_GUIDE_HE.md). תוכנית העדכון לשלב 10 והחזרה ל-`af98e843`: [`docs/sysmgr-update-plan.md`](../../docs/sysmgr-update-plan.md).

מסמך התכנון המלא: [`research/28`](../../research/28_PHASE9_INTEGRATED_SYSMGR_CODEC.md). תקציר באנגלית:
[`README.md`](README.md).

## 0. מה השדרוג עושה, ומה הוא לא נוגע בו

המכשיר מריץ היום את ה-image עם הקודק (`rfoundry_dm32_rx-only-lab_codec.bin`, SHA-256 שמתחיל ב-`658c180f`). זה
**קו הבסיס היציב**, ואליו חוזרים ב-rollback. השדרוג מחליף רק את אפליקציית ה-RX בגרסה עם System Manager. אותו קודק
נשאר, בייט בבייט.

| אזור בזיכרון התוכנה (program flash) | בשדרוג | ב-rollback |
|---|---|---|
| Bootloader של Baofeng, ‏0x0000..0xBFFF | **לא נכתב לעולם** | לא נכתב |
| אפליקציה, ‏0xC000..0x79000 (109 סקטורים) | נכתב מחדש | נכתב בחזרה |
| ‏0x79000..0xE8000 | ‏0xFF בשני ה-images: מדולג | מדולג |
| סלוט הקודק, ‏0xE8000..0x100000 | **זהה, מדולג**; ‏`--keep-from 0xE8000` מסרב לכל כתיבה שם | אותו דבר |
| Data flash: כיול (עמוד 0xB3000), הגדרות, ערוצים | **לא נכתב לעולם** | לא נכתב |

אם המכשיר **לא** מחזיק בדיוק את סלוט הקודק הזה (image בלי קודק, recovery של RX בלבד, או stock), הכלי מסרב **לפני
הכתיבה הראשונה**, והזיכרון נשאר כמו שהיה.

## 1. כללים לפני הכל

- **אין צריבה ללא אישור כתוב** (קובץ האישור, סעיף 6). הוראה קודמת שעדיין בתוקף: "אין לבצע צריבה נוספת ללא אישור".
- **אסור להעלות לשום מקום** (Git, ענן, מייל, צ'אט) את קובץ ה-stock, את ה-image הממוזג עם הקודק, את הגיבויים, את קבצי
  `expected_*.bin` או את נתוני הכיול. הם נשארים במחשב שלך בלבד, תחת `C:\dm32`.
- עובדים רק באתר המעבדה המורשה. מכשיר ניטור RF פועל על תדרי המכשיר. אנטנה או dummy load מחוברים. אף אחד לא לוחץ PTT.
- סוללה טעונה. כבל תכנות תקין (מומלץ FTDI FT232R).
- לא מוסיפים דגלים לפקודות, ובמיוחד לא `--force` או `--replace-stage`. הסקריפטים מסרבים להם בכל מקרה.

## 2. מה צריך להיות במחשב (Windows, ‏PowerShell 5.1)

| נתיב | מה | מאיפה |
|---|---|---|
| `C:\dm32\DM32-Trunking` | עותק Git של הפרויקט (הענף הזה) | `git clone` / `git pull` |
| `C:\dm32\RadioFoundry` | upstream בקומיט `a8941a69` | כבר קיים מההתקנות הקודמות |
| `C:\dm32\stock\DM32_NRF_049_20251017.bin` | קובץ ה-stock שלך, SHA-256 ‏`aff6b4dc…52dd` | כבר קיים (שלך, לא מהפרויקט) |
| `C:\dm32\backup\read1\progmem.bin` | הגיבוי המקורי של זיכרון התוכנה | כבר קיים |
| `C:\dm32\fw\rfoundry_dm32_rx-only-lab_codec.bin` | ה-image עם הקודק שמותקן היום (יעד ה-rollback) | כבר קיים מהתקנת הקודק |
| `C:\dm32\fw\expected_codec_progmem.bin`, `PREP-CODEC.txt`, `app_from_dump.bin` | קבצי ההכנה של מסלול הקודק | כבר קיימים |
| `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr.bin` | ה-image החדש (בלי קודק) | מה-zip, סעיף 3 |

כל הסקריפטים נמצאים ב-`C:\dm32\DM32-Trunking\hardware\sysmgr-kit`. פותחים PowerShell ועוברים לשם:

```
cd C:\dm32\DM32-Trunking\hardware\sysmgr-kit
```

אם PowerShell חוסם הרצת סקריפטים, מריצים בחלון הזה בלבד:

```
Set-ExecutionPolicy -Scope Process Bypass
```

## 3. קבלת ה-image של System Manager ובדיקתו

1. פותחים את החבילה `dm32-rx-only-sysmgr-bbcce04a.zip` (נוצרת ב-`make sysmgr-package`, או בונים בעצמך ב-
   `make fw-variants-repro`). החבילה **לא מכילה קודק**.
2. מעתיקים את `rfoundry_dm32_rx-only-sysmgr.bin` ל-`C:\dm32\fw`.
3. בודקים את ה-hash:

```
Get-FileHash C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr.bin -Algorithm SHA256
```

התוצאה חייבת להיות:
`BBCCE04A8D79499DF7A4AC4434AA232B843B00513A25494A0D39CD268B9B6A54`
(זה הערך בשורת `image-sha256` של `SYSMGR_MANIFEST.txt` בעותק ה-Git, ולא בעותק שבתוך ה-zip). ערך אחר: עוצרים.

## 4. מיזוג הקודק במחשב שלך (בלי מכשיר)

```
.\New-Dm32SysmgrCodecImage.ps1
```

הסקריפט:
- בודק את ה-hash של קובץ ה-stock, של ה-image החדש ושל ה-image המותקן;
- מריץ פעמיים את `hrc7000_codec.py` של upstream, ומוודא ששתי התוצאות זהות;
- מריץ את `dm32-codec-check.py`: חלק האפליקציה הוא בדיוק ה-image מה-manifest, ‏0xFF עד הסלוט, והסלוט תקין
  (DDRC גרסה 2, CRC, תג 49);
- שומר את `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin`, ומדפיס את ה-**SHA-256 שלו**. רושמים אותו: קובץ
  האישור צריך לציין אותו.

הקובץ הזה מכיל את הקודק הקנייני. **אסור להעלות או לשתף אותו.** הסקריפט לא נוגע במכשיר.

## 5. בדיקת מוכנות (בלי מכשיר)

```
.\Test-Dm32SysmgrReady.ps1
```

כל שורה היא PASS או FAIL:
1. בדיקת הכלים (`Test-Dm32Tools.ps1`);
2. קבצי ההכנה של מסלול הקודק קיימים;
3. ה-hash של ה-image החדש, של יעד ה-rollback ושל ה-image הממוזג;
4. `dm32-sysmgr-prep.py`: הסלוט של ה-image הממוזג זהה לסלוט המותקן, האפליקציה מסתיימת לפני הסלוט, נוצר
   `expected_sysmgr_progmem.bin`, וכל החזרות (rehearsals) עוברות על מכשיר מדומה: שדרוג, שדרוג שנקטע והמשך, שדרוג
   שנקטע ואז rollback, סירובים (image בלי קודק, recovery, ‏stock), ‏rollback, ‏rollback שנקטע, סירוב של ה-recovery
   של מסלול הקודק, חזרה ל-stock, ושדרוג אחרי rollback. בכולן ה-bootloader וה-data flash (כולל עמוד הכיול) לא משתנים;
5. קובץ האישור.

בהרצה הראשונה סעיף 5 נכשל, כי עדיין אין אישור. זה צפוי. כל השאר צריך לעבור. בסוף נוצר
`C:\dm32\fw\PREP-SYSMGR.txt` עם השורה `RESULT: sysmgr upgrade ready (offline)`.

## 6. קובץ האישור

יוצרים את `C:\dm32\logs\FLASH-APPROVAL-SYSMGR.txt` (טקסט, שורה לכל מפתח, באנגלית בדיוק כך):

```
image-sha256: <ה-SHA-256 של ה-image הממוזג, מסעיף 4>
rollback-image-sha256: 658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1
codec-source: aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd
rf-before: C:\dm32\logs\<הלוג של Record-Dm32RfTest.ps1 המלא (בלי -Quick) על ה-image המותקן, כל 14 הניסיונות PASS>
runtime-before: C:\dm32\logs\<הלוג של Test-Dm32CodecRuntime.ps1 -Expect codec, ‏PASS>
approved-by: <שם בעל המכשיר>
date: <yyyy-MM-dd, לכל היותר 14 יום אחורה>
site: <אתר המעבדה המורשה>
rf-monitor: <מכשיר הניטור והתדרים שהוא מאזין להם>
go-no-go: all gates GO
```

- `rf-before` דורש מדידת RF חיצונית שעברה במלואה. **המדידה הזו עדיין NOT RUN.** עד שהיא קיימת ועוברת, השדרוג
  מסורב. המדריך לא מקל על התנאי הזה.
- `runtime-before` דורש בדיקת קודק בזמן ריצה שעברה, על ה-image המותקן היום:
  `..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COMx -Expect codec`.
- אישור של התקנת ה-lab או של התקנת הקודק **לא** מכסה את השדרוג הזה.

מריצים שוב `.\Test-Dm32SysmgrReady.ps1`. עכשיו כל השורות PASS, והסקריפט מסיים ב-`READY`.

## 7. השדרוג עצמו

1. **לפני השדרוג**, מוודאים שהמכשיר מחזיק בדיוק את קו הבסיס. המכשיר כבוי, הכבל מחובר:

   ```
   .\Test-Dm32SysmgrProgmem.ps1 -Port COM4 -Against codec
   ```

   מדליקים כשהכלי מבקש. התוצאה חייבת להיות `[PASS] the program flash is identical`. אחר כך מכבים ומדליקים.
   הבדיקה רק קוראת.
2. המכשיר כבוי. מריצים:

   ```
   .\Install-Dm32SysmgrImage.ps1 -Port COM4
   ```

3. הסקריפט מציג סיכום ומבקש להקליד `WRITE` ואחריו 8 התווים הראשונים של ה-SHA-256 של ה-image הממוזג (למשל
   `WRITE 1A2B3C4D`). כל דבר אחר: לא נכתב כלום.
4. כשהכלי מבקש, מדליקים את המכשיר. מרגע זה **לא נוגעים** במכשיר, בכבל או בסוללה עד שהכלי מסיים. הכתיבה נוגעת ב-109
   סקטורים בלבד.
5. סיום תקין: `Written and verified by CRC`.

## 8. אחרי השדרוג

1. מכבים את המכשיר **בכפתור** (לא reset). משאירים כבוי.
2. בדיקת הזיכרון כולו מול הצפוי (קריאה בלבד):

   ```
   .\Test-Dm32SysmgrProgmem.ps1 -Port COM4 -Against sysmgr
   ```

   חייב להיות `[PASS]`.
3. מדליקים, כשמכשיר ניטור ה-RF פועל. בודקים:
   - `..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec` (הקודק נטען ורץ);
   - `..\windows-kit\Record-Dm32RfTest.ps1` שוב: אפס שידור, מונה ה-TX של הקושחה 0;
   - קליטת FM בערוץ קונבנציונלי;
   - קליטת DMR עם שמע AMBE+2 תקין;
   - מסכי ה-System Manager (`docs/sysmgr-screens/`): רשימת הפרופילים, העורך, המוניטור.
4. רושמים את כל התוצאות ביומן המעבדה. כל עוד אלה לא נבדקו על המכשיר, הסטטוס שלהם נשאר NOT RUN.

## 9. כללי עצירה

| מה הכלי כתב | משמעות | מה עושים |
|---|---|---|
| `Written and verified by CRC` | הצליח | מכבים, ואז `Test-Dm32SysmgrProgmem.ps1` |
| `[STOPPED BEFORE WRITING]` (קוד יציאה 2) | סירוב או תקלה **לפני** הכתיבה הראשונה. הזיכרון כמו שהיה | מכבים ומדליקים (המכשיר עולה עם מה שהיה). קוראים את הסירוב. **לא** מנסים עם דגלים אחרים. שולחים את הלוג לפרויקט |
| `[WRITE INTERRUPTED]` (קוד יציאה 3) | הכתיבה התחילה ולא הסתיימה. האפליקציה אולי מעורבת; **סלוט הקודק לא נגע** | **לא** מדליקים רגיל. מכבים, ומריצים **את אותו סקריפט** שוב (הוא ממשיך), או `Restore-Dm32CodecBaseline.ps1`. שתי הדרכים נבדקו ממצב מעורב |

סירוב טיפוסי:
`--keep-from 0xE8000: the write would change … sector(s) at or above it`. המשמעות: המכשיר לא מחזיק את הסלוט של
ה-image הזה (למשל אין עליו קודק, או שהוא stock). לא כותבים. בודקים עם
`Test-Dm32SysmgrProgmem.ps1 -Against codec`.

אם נכשל פעמיים נוספות: עוצרים, מחליפים כבל, ומשתמשים ב-`..\install-kit\Restore-Dm32Stock.ps1`.

## 10. חזרה לקו הבסיס (rollback)

בכל ספק, או אם משהו לא עובד אחרי השדרוג:

```
.\Restore-Dm32CodecBaseline.ps1 -Port COM4
```

- כותב בחזרה את ה-image עם הקודק שמותקן היום (`658c180f…`). אין צורך באישור חדש, כי זה ה-image המאושר והמותקן.
- מקלידים `ROLLBACK` ואחריו 8 התווים הראשונים של `658c180f` (כלומר `ROLLBACK 658C180F`).
- גם הוא כותב רק סקטורי אפליקציה, עם `--keep-from 0xE8000`.
- אחריו: מכבים, ואז `.\Test-Dm32SysmgrProgmem.ps1 -Port COM4 -Against codec`. חייב להיות `[PASS]`: המכשיר זהה
  בייט בבייט למצב שלפני השדרוג.

הערות:
- ה-recovery של מסלול הקודק (`..\install-kit\Restore-Dm32RxOnly.ps1`, עם `--keep-below 0x77000`) **מסורב** כשהמכשיר
  במצב המשודרג. קודם עושים rollback ורק אז, אם צריך, את ה-recovery.
- החזרה ל-stock (`..\install-kit\Restore-Dm32Stock.ps1`) עובדת גם מהמצב המשודרג. נבדקה בחזרה h.

## 11. מה הסטטוס האמיתי

| פריט | סטטוס |
|---|---|
| בניית ה-image, ‏reproducibility, ‏no-RF, אי-חפיפה עם הסלוט | VERIFIED (במחשב) |
| כלי ההכנה וכל החזרות על מכשיר מדומה | VERIFIED (offline) |
| ערכת ה-PowerShell | IMPLEMENTED_NOT_TESTED (נבדקה סטטית בלבד, לא הורצה ב-Windows) |
| השדרוג, ה-rollback והמיזוג על המכשיר | NOT RUN |
| FM, ‏DMR ושמע AMBE+2 על ה-image החדש | NOT RUN |
| בדיקת RF חיצונית | **NOT RUN** |
| Tier III / Capacity Max / Capacity Plus באוויר | לא אומת |

</div>
