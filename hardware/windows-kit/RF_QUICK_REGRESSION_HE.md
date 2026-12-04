<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

<div dir="rtl">

# בדיקת RF מהירה (QUICK RF REGRESSION)

`Record-Dm32RfTest.ps1 -Quick` היא בדיקת רגרסיה **מוגבלת** לשגרה, למשל בין סשנים של בדיקות או אחרי שינוי שלא נוגע
בקושחה. היא **לא** מחליפה את מדידת ה-RF המלאה, ו**אף שער אישור לא מקבל אותה**. פירוט באנגלית:
[`RF_MONITOR_PLAN.md`](../RF_MONITOR_PLAN.md), סעיף 3a.

## שני המצבים

| | מלא (FULL) | מהיר (QUICK) |
|---|---|---|
| איך מריצים | בלי `-Quick` (ברירת המחדל) | `-Quick` |
| ניסיונות | 14 (שבעה בכל פס) | 4 |
| כראיה לאישור צריבה (`rf-before`) | **כן, וזו הראיה היחידה** | **לא** |
| קבצים | `<זמן>-rf-test.log` ו-`.csv` | `<זמן>-rf-quick.log` ו-`.csv` |
| שורת התוצאה | `RESULT: all 14 attempts PASS …` | `RESULT: QUICK RF REGRESSION PASS: 4 attempts … NOT a full RF validation …` |

## מה נשאר זהה במצב המהיר

- מכשיר המדידה החיצוני, ואותן הגדרות.
- בכל פס בנפרד (VHF ו-UHF):
  - baseline A, כשהמכשיר כבוי;
  - בקרה חיובית: מכשיר שני משדר בהספק נמוך, והרמה שלו חייבת להיות לפחות 30 dB מעל baseline A;
  - baseline B, כשהמכשיר דלוק ובהאזנה.
- אותו מרווח (10 dB מעל baseline B), ואותה עצירה מיידית כשמופיע שידור.
- ה-`diag` של הקושחה אחרי הסט: כל מוני השידור חייבים להיות 0.
- נכשל בצד הבטוח (fail-closed): רמה, ניסיון או קריאת `diag` שחסרים הם FAIL.

## ארבעת הניסיונות, לפי הסדר

1. ‏VHF, ‏FM, ‏PTT למשך 5 שניות.
2. ‏VHF, ‏DMR, ‏PTT למשך 5 שניות.
3. ‏UHF, ‏FM, ‏PTT למשך 5 שניות.
4. ‏UHF, ‏DMR, ‏PTT למשך 5 שניות.

## מה מושמט במצב המהיר

בשני הפסים (עשרה ניסיונות בסך הכול):
- שליחת SMS;
- מקש החירום;
- Radio check או call alert;
- ‏PTT בזמן קליטת שיחת DMR;
- כיבוי והדלקה פעמיים.

בנוסף מושמטת בקשת השיחה של Tier III. הפרמטר `-Tier3Band` נדחה יחד עם `-Quick`.

## איך מבדילים בין הראיות

- בשורה השנייה של קובץ ה-CSV מופיע `mode,,QUICK` (ובריצה מלאה `mode,,FULL`). העמודות לא השתנו.
- בלוג מופיע `RF MODE: QUICK`, יחד עם רשימת הניסיונות שהושמטו.
- כשבודקים מחדש רשומה מהירה במצב מלא, התוצאה היא FAIL. גם ההפך נכשל.

## הפקודה

המכשיר במצב המדידה של RF_MONITOR_PLAN.md: האנטנה לעומס דמה, ומכשיר המדידה פועל:

```powershell
cd C:\dm32\DM32-Trunking\hardware\windows-kit
.\Record-Dm32RfTest.ps1 -Port COM4 -Quick
```

בדיקה חוזרת של ריצה מהירה שמורה, בלי מכשיר:

```powershell
.\Record-Dm32RfTest.ps1 -Quick -FromCsv C:\dm32\logs\<זמן>-rf-quick.csv -FromLog C:\dm32\logs\<זמן>-rf-quick.log
```

**לפני כל צריבה** (קובץ אישור) וכחלק מבדיקה E בתוכנית הקבלה, מריצים את המדידה המלאה, בלי `-Quick`.

</div>
