<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

<div dir="rtl">

# מדריך התקנה מקוצר: עדכון משלב 10 לשלב 10.3, וחזרה

**סטטוס:**
- המדריך לא בוצע מעולם על מכשיר.
- **צריבה פיזית עדיין לא אושרה.** חלון של 111 סקטורים ו-`--keep-from 0x7B000` אושרו רק לפיתוח, סקירה וסימולציה.
- הערכה רצה במלואה רק ב-CI של Windows (PowerShell 5.1), מול מכשיר מדומה ועם קבצים סינתטיים.
- Tier III, Capacity Max ו-Capacity Plus **לא אומתו**. השידור נשאר כבוי.

פרטים באנגלית: [`README.md`](README.md). תכנון ותוצאות: [`research/29c`](../../research/29c_PHASE10_3_UPGRADE_KIT.md).
בדיקות הקבלה: [`docs/hardware-acceptance-p103.md`](../../docs/hardware-acceptance-p103.md).

## 0. נקודת המוצא והיעד

| | עכשיו (שלב 10) | יעד (שלב 10.3) |
|---|---|---|
| Firmware | ‏`git=928a40b9` | ‏`git=31278dd3` |
| קודק | ‏`dm32-049` | ‏`dm32-049` (אותו סלוט בדיוק) |
| image משולב | ‏`4bbc68e9…2b05` | נגזר במחשב שלכם (`PREP-SYSMGR-P103.txt`) |
| program flash | ‏`080eaf79…40e6` | ‏`expected_p103_progmem.bin` |
| אפליקציה | ‏449,576 B, ‏110 סקטורים | ‏451,196 B, ‏111 סקטורים (`7ef684f5…2ee9`) |

- **rollback ראשי:** ה-image המותקן של שלב 10, ‏`4bbc68e9`.
- **התאוששות משנית:** ה-image של שלב 9, ‏`af98e843`.
- נכתבים רק 111 סקטורי האפליקציה (0xC000..0x7B000).
- ה-bootloader, הסלוט של הקודק, הכיול, ה-data flash והפרופילים **לא נכתבים לעולם**.
- אם המכשיר לא מחזיק בדיוק את `080eaf79`, הכלי מסרב לפני הסקטור הראשון.

## 1. כללים

- **אין צריבה ללא אישור כתוב נפרד של הבעלים.** ההוראה "אין לבצע צריבה נוספת ללא אישור" בתוקף.
- לא מעלים לשום מקום את ה-images עם הקודק, את קבצי `expected_*.bin`, את הגיבויים, את הכיול ואת הפרופילים.
- עובדים במעבדה מורשית: ניטור RF פועל, ו-dummy load או מנחת מחוברים. אף אחד לא לוחץ PTT.
- משתמשים רק בפרופילים סינתטיים. לא מוסיפים דגלים לפקודות.

## 2. הכנה (בלי מכשיר)

```powershell
cd C:\dm32\DM32-Trunking
git pull
cd C:\dm32\DM32-Trunking\hardware\sysmgr-p103-kit
Get-FileHash C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin
```

הפקודה האחרונה חייבת להציג `4BBC68E92C60F8050073ED8D627EA1ABEE332F2D6D533FB226655876A47D2B05`. אם מופיע ערך אחר:
**עוצרים**.

אחר כך פותחים את `dm32-rx-only-sysmgr-p103-<sha8>.zip`, בודקים את ה-image ומעתיקים אותו:

```powershell
Get-FileHash .\rfoundry_dm32_rx-only-sysmgr-p103.bin
Select-String '^image-sha256' C:\dm32\DM32-Trunking\hardware\sysmgr-p103-kit\SYSMGR_P103_MANIFEST.txt
Copy-Item .\rfoundry_dm32_rx-only-sysmgr-p103.bin C:\dm32\fw\
```

שני הערכים חייבים להיות `7ef684f5…2ee9`.

## 3. בדיקות לפני (קריאה בלבד)

```powershell
.\Test-Dm32P103Progmem.ps1 -Port COM4 -Against p10
..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Port COM4 -Label before-p103
.\New-Dm32P103Image.ps1
```

- הבדיקה הראשונה חייבת להציג `RESULT: PASS`.
- ה-image צריך להציג `update-sectors: 111 of 111 at most` ואת `RESULT: sysmgr Phase 10.3 update ready (offline)`.

## 4. ראיות ואישור

הבדיקות רצות על המכשיר כשהוא עדיין על `928a40b9`:

```powershell
..\windows-kit\Record-Dm32RfTest.ps1 -Port COM4
..\windows-kit\Test-Dm32CodecRuntime.ps1 -Port COM4 -Expect codec -PttUe
```

- בדיקת RF חייבת להיות **מלאה (FULL)**, כלומר בלי `-Quick`: ‏14 ניסיונות, שני תחומי התדר, ביקורות חיוביות, ומוני
  השידור על 0.
- בדיקת **QUICK** ‏(4 ניסיונות) היא בדיקת רגרסיה בלבד. היא לא מתקבלת כראיה לאישור.
- בדיקת ה-runtime חייבת לרוץ חי על המכשיר (לא מ-`-FromLog`).

```powershell
.\New-Dm32P103ApprovalFile.ps1 -ApprovedBy 'Your Name' -Site 'Lab' -RfMonitor 'SDR 136-174 / 400-480 MHz' -RfLog C:\dm32\logs\<rf-full>.log -RuntimeLog C:\dm32\logs\<runtime>.log -ProfileExport C:\dm32\profiles\<before-p103>.json -GoNoGo 'all gates GO'
.\Test-Dm32P103Ready.ps1
```

- `Test-Dm32P103Ready.ps1` חייב להציג READY.
- אם הקובץ נדחה, מריצים `.\New-Dm32P103ApprovalFile.ps1 -Check C:\dm32\logs\FLASH-APPROVAL-P103.txt` כדי לראות למה.

## 5. העדכון (כותב למכשיר: רק עם אישור כתוב)

```powershell
.\Install-Dm32P103Image.ps1 -Port COM4
```

- הסקריפט מבקש להקליד `WRITE <8 תווים ראשונים של ה-SHA>`.
- בסיום: מכבים את המכשיר, ואז מריצים:

```powershell
.\Test-Dm32P103Progmem.ps1 -Port COM4 -Against p103
.\Test-Dm32P103Runtime.ps1 -Port COM4 -Image p103 -PttUe
..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Port COM4 -Label after-p103
```

- בדיקת ה-progmem חייבת להיות PASS.
- ה-runtime חייב להציג `git=31278dd3`.
- ה-`records-sha256` של `before-p103` ושל `after-p103` חייבים להיות שווים.
- אחר כך עוברים על תוכנית הקבלה.

## 6. חזרה

**rollback ראשי, לשלב 10 (`4bbc68e9`):**

```powershell
..\sysmgr-update-kit\Export-Dm32Profiles.ps1 -Port COM4 -Label before-rollback
.\Restore-Dm32P10Baseline.ps1 -Port COM4
.\Test-Dm32P103Progmem.ps1 -Port COM4 -Against p10
.\Test-Dm32P103Runtime.ps1 -Port COM4 -Image p10
```

- מקלידים `ROLLBACK <sha8>`.
- פורמט הפרופילים לא השתנה, ולכן הפרופילים נקראים זהים על שלב 10.

**התאוששות משנית, לשלב 9 (`af98e843`),** רק אם ה-rollback הראשי לא מצליח:

```powershell
.\Restore-Dm32P9Recovery.ps1 -Port COM4
.\Test-Dm32P103Progmem.ps1 -Port COM4 -Against sysmgr
```

- מקלידים `RECOVER <sha8>`.
- אם יש אזהרות פרופיל (WARN), צריך להוסיף `-AcceptProfileWarnings`.
- פרופיל מסוכן (HAZARD) נדחה.

## 7. עצירה והתאוששות

| מצב | מה עושים |
|---|---|
| `[REFUSED]` לפני הכתיבה | לא נכתב כלום. מתקנים את מה שכתוב בשורה. |
| `RESULT: NOT WRITTEN` (קוד 2) | לא נכתב כלום. בודקים `-Against p10`. לא מנסים שוב. |
| `RESULT: INTERRUPTED` (קוד 3) | מכבים. לא מדליקים רגיל. מריצים **שוב את אותו סקריפט**. |
| קטיעה, ואי אפשר לייצא פרופילים | `.\Restore-Dm32P10Baseline.ps1 -Port COM4 -Emergency`, ואחריו `-Against p10` |
| גם זה נכשל | `.\Restore-Dm32P9Recovery.ps1 -Port COM4 -Emergency`, ואחריו `-Against sysmgr` |
| שני ניסיונות כושלים | עוצרים. מחליפים כבל (FTDI FT232R) ומדווחים. |

כל המצבים האלה תורגלו: בסימולציה (חזרות a-n) וב-CI של Windows.

</div>
