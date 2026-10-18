/**
 * ============================================================================
 * اسکریپت کامل همگام‌سازی دوطرفه لحظه‌ای کافه بردگیم با Google Sheets
 * (بدون نیاز به Google Cloud Console، بدون نیاز به کارت بانکی، و بدون نیاز به credentials.json)
 * ============================================================================
 *
 * نحوه نصب در ۶۰ ثانیه:
 * ۱. فایل Google Sheet خود را باز کنید.
 * ۲. از منوی بالا روی Extensions -> Apps Script کلیک کنید.
 * ۳. تمام کدهای پیش‌فرض داخل فایل Code.gs را پاک کرده و این کد را جایگزین کنید و ذخیره (Ctrl+S) نمایید.
 * ۴. از بالا سمت راست روی دکمه آبی Deploy -> New deployment کلیک کنید.
 * ۵. روی آیکون چرخ‌دنده (Select type) کلیک کرده و گزینه Web app را انتخاب کنید:
 *    - Execute as: Me (حساب جیمیل خودتان)
 *    - Who has access: Anyone (بسیار مهم تا سرور کافه بتواند بدون محدودیت به آن متصل شود)
 * ۶. روی Deploy کلیک کرده، دسترسی (Authorize access) را تایید کنید و لینک Web App
 *    (که با https://script.google.com/macros/s/.../exec شروع می‌شود) را کپی کنید.
 * ۷. در نرم‌افزار کافه بردگیم -> صفحه «بازی‌ها» -> دکمه «Google Sheets Sync»،
 *    لینک کپی‌شده را در فیلد «آدرس Web App یا لینک Google Sheet» قرار داده و ذخیره کنید!
 */

const SHEET_HEADERS = [
  "Number",
  "Name",
  "Original",
  "Owener",
  "Position",
  "Genre",
  "total playtime",
  "session count",
  "is playing"
];

// (اختیاری) اگر سرور نرم‌افزار کافه شما روی اینترنت عمومی/دامنه در دسترس است،
// می‌توانید آدرس وبهوک آن را اینجا قرار دهید تا به محض ویرایش سلول در شیت (onEdit)، در کمتر از ۱ ثانیه به سرور اطلاع دهد.
// توجه: حتی اگر سرور شما روی سیستم محلی (localhost) باشد و این مقدار خالی بماند،
// خودِ سرور کافه هر چند ثانیه یک‌بار تغییرات شیت را از طریق همین Web App می‌خواند (Pull) و نیازی به تنظیم این خط نیست!
const OPTIONAL_BACKEND_WEBHOOK_URL = ""; // مثال: "https://your-domain.com/api/v1/boardgames/google-sheets/webhook"

/**
 * دریافت یا ساخت تب (Sheet) مورد نظر و تضمین وجود هدر استاندارد ۹ ستونی در ردیف اول
 */
function getOrInitSheet(sheetName) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = sheetName ? ss.getSheetByName(sheetName) : ss.getSheets()[0];
  if (!sheet) {
    sheet = ss.insertSheet(sheetName || "Sheet1");
  }

  const lastRow = sheet.getLastRow();
  if (lastRow === 0) {
    sheet.getRange(1, 1, 1, SHEET_HEADERS.length).setValues([SHEET_HEADERS]);
    styleHeaderRow(sheet);
  } else {
    const firstRow = sheet.getRange(1, 1, 1, SHEET_HEADERS.length).getValues()[0];
    let headerMismatch = false;
    for (let i = 0; i < SHEET_HEADERS.length; i++) {
      if (String(firstRow[i] || "").trim() !== SHEET_HEADERS[i]) {
        headerMismatch = true;
        break;
      }
    }
    if (headerMismatch) {
      sheet.getRange(1, 1, 1, SHEET_HEADERS.length).setValues([SHEET_HEADERS]);
      styleHeaderRow(sheet);
    }
  }
  return sheet;
}

/**
 * زیباسازی ردیف اول (هدر ستون‌ها) در گوگل شیت
 */
function styleHeaderRow(sheet) {
  const headerRange = sheet.getRange(1, 1, 1, SHEET_HEADERS.length);
  headerRange
    .setFontWeight("bold")
    .setBackground("#1e293b")
    .setFontColor("#ffffff")
    .setHorizontalAlignment("center");
  sheet.setFrozenRows(1);
}

/**
 * خواندن تمامی ردیف‌های شیت (ستون A تا I) و بازگرداندن به صورت آرایه دو بعدی
 */
function readAllRowsFromSheet(sheet) {
  const lastRow = sheet.getLastRow();
  if (lastRow <= 0) {
    return [SHEET_HEADERS];
  }
  const values = sheet.getRange(1, 1, lastRow, SHEET_HEADERS.length).getValues();
  return values.map(function (row, idx) {
    if (idx === 0) return SHEET_HEADERS;
    return [
      row[0],                                              // 1. Number (int)
      String(row[1] || "").trim(),                         // 2. Name (string)
      String(row[2] || "yes").trim(),                      // 3. Original (yes/no)
      String(row[3] || "کافه").trim(),                     // 4. Owener (string)
      String(row[4] || "نامشخص").trim(),                   // 5. Position (string)
      String(row[5] || "استراتژی").trim(),                 // 6. Genre (string)
      Number(row[6] || 0),                                 // 7. total playtime (minute)
      Number(row[7] || 0),                                 // 8. session count (int)
      String(row[8] || "no").trim()                        // 9. is playing (yes/no)
    ];
  });
}

/**
 * پاسخ به درخواست‌های GET (برای تست سلامت لینک یا خواندن سریع ردیف‌ها)
 */
function doGet(e) {
  try {
    const sheetName = (e && e.parameter && e.parameter.sheet_name) ? e.parameter.sheet_name : "Sheet1";
    const sheet = getOrInitSheet(sheetName);
    const rows = readAllRowsFromSheet(sheet);

    return ContentService
      .createTextOutput(JSON.stringify({
        status: "ok",
        mode: "google_apps_script_webapp",
        sheet_name: sheet.getName(),
        headers: SHEET_HEADERS,
        rows: rows
      }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({
        status: "error",
        message: String(err)
      }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

/**
 * پاسخ به درخواست‌های POST ارسالی از بک‌اند FastAPI کافه بردگیم
 * پشتیبانی از عملیات‌های:
 * 1. action = "read_all"    -> دریافت تمام ردیف‌های شیت برای همگام‌سازی معکوس (Sheet -> DB)
 * 2. action = "write_all"   -> بازنویسی کامل جدول بازی‌ها (Push All)
 * 3. action = "upsert_rows" -> آپدیت لحظه‌ای یک یا چند بازی تغییریافته (شروع/پایان بازی، ویرایش بازی)
 */
function doPost(e) {
  const lock = LockService.getScriptLock();
  // جلوگیری از تداخل همزمانی (Race Condition) در صورت ارسال چند آپدیت پشت سر هم
  lock.waitLock(15000);

  try {
    const rawBody = (e && e.postData && e.postData.contents) ? e.postData.contents : "{}";
    const payload = JSON.parse(rawBody);
    const action = String(payload.action || "read_all").trim();
    const sheetName = String(payload.sheet_name || "Sheet1").trim();
    const sheet = getOrInitSheet(sheetName);

    // ۱. خواندن تمام ردیف‌ها (Pull: Sheet -> DB)
    if (action === "read_all") {
      const rows = readAllRowsFromSheet(sheet);
      return jsonResponse({
        status: "ok",
        action: "read_all",
        rows: rows
      });
    }

    // ۲. نوشتن یکجای تمام بازی‌ها (Full Push: DB -> Sheet)
    if (action === "write_all") {
      const incomingRows = Array.isArray(payload.rows) ? payload.rows : [SHEET_HEADERS];
      const normalizedRows = incomingRows.map(function (r, idx) {
        if (idx === 0) return SHEET_HEADERS;
        return normalizeGameRow(r);
      });

      const currentLastRow = sheet.getLastRow();
      if (currentLastRow > normalizedRows.length) {
        sheet
          .getRange(normalizedRows.length + 1, 1, currentLastRow - normalizedRows.length, SHEET_HEADERS.length)
          .clearContent();
      }

      if (normalizedRows.length > 0) {
        sheet
          .getRange(1, 1, normalizedRows.length, SHEET_HEADERS.length)
          .setValues(normalizedRows);
        styleHeaderRow(sheet);
      }

      SpreadsheetApp.flush();
      return jsonResponse({
        status: "ok",
        action: "write_all",
        written_rows: normalizedRows.length - 1
      });
    }

    // ۳. آپدیت یا درج هوشمند ردیف‌های تغییریافته (Real-time Upsert: DB -> Sheet)
    if (action === "upsert_rows") {
      const incomingRows = Array.isArray(payload.rows) ? payload.rows : [];
      if (incomingRows.length === 0) {
        return jsonResponse({ status: "ok", action: "upsert_rows", updated: 0, appended: 0 });
      }

      const existingData = readAllRowsFromSheet(sheet);
      // نگاشت Number (شناسه بازی در ستون اول) به شماره ردیف در شیت (1-based)
      const idToRowNumber = {};
      for (let i = 1; i < existingData.length; i++) {
        const gameId = parseInt(existingData[i][0], 10);
        if (!isNaN(gameId)) {
          idToRowNumber[gameId] = i + 1;
        }
      }

      let updatedCount = 0;
      const rowsToAppend = [];

      for (let j = 0; j < incomingRows.length; j++) {
        const cleanRow = normalizeGameRow(incomingRows[j]);
        const gid = parseInt(cleanRow[0], 10);
        if (isNaN(gid)) continue;

        if (idToRowNumber[gid]) {
          const targetRowIdx = idToRowNumber[gid];
          sheet.getRange(targetRowIdx, 1, 1, SHEET_HEADERS.length).setValues([cleanRow]);
          updatedCount++;
        } else {
          rowsToAppend.push(cleanRow);
        }
      }

      if (rowsToAppend.length > 0) {
        const startRow = Math.max(2, sheet.getLastRow() + 1);
        sheet
          .getRange(startRow, 1, rowsToAppend.length, SHEET_HEADERS.length)
          .setValues(rowsToAppend);
      }

      SpreadsheetApp.flush();
      return jsonResponse({
        status: "ok",
        action: "upsert_rows",
        updated: updatedCount,
        appended: rowsToAppend.length
      });
    }

    return jsonResponse({
      status: "error",
      message: "Unknown action: " + action
    });
  } catch (err) {
    return jsonResponse({
      status: "error",
      message: String(err)
    });
  } finally {
    lock.releaseLock();
  }
}

/**
 * استانداردسازی ساختار ۹ ستونی هر ردیف بازی (پشتیبانی خودکار از آرایه‌های ۹ ستونی و ۸ ستونی قدیمی)
 */
function normalizeGameRow(r) {
  if (!Array.isArray(r)) return [0, "", "yes", "کافه", "نامشخص", "استراتژی", 0, 0, "no"];
  // اگر آرایه ۸ ستونی قدیمی ارسال شده باشد (ستون دوم yes/no است)
  const isLegacy8Col = (r.length === 8 && (String(r[1]).toLowerCase() === "yes" || String(r[1]).toLowerCase() === "no"));
  if (isLegacy8Col) {
    return [
      parseInt(r[0], 10) || 0,                                                   // 1. Number (int)
      "",                                                                        // 2. Name (string)
      String(r[1] || "yes").toLowerCase() === "no" ? "no" : "yes",               // 3. Original (yes/no)
      String(r[2] || "کافه").trim(),                                             // 4. Owener (string)
      String(r[3] || "نامشخص").trim(),                                           // 5. Position (string)
      String(r[4] || "استراتژی").trim(),                                         // 6. Genre (string)
      Math.max(0, Math.round(Number(r[5] || 0))),                                // 7. total playtime (minute)
      Math.max(0, parseInt(r[6], 10) || 0),                                      // 8. session count (int)
      String(r[7] || "no").toLowerCase() === "yes" ? "yes" : "no"                // 9. is playing (yes/no)
    ];
  }
  return [
    parseInt(r[0], 10) || 0,                                                   // 1. Number (int)
    String(r[1] || "").trim(),                                                 // 2. Name (string)
    String(r[2] || "yes").toLowerCase() === "no" ? "no" : "yes",               // 3. Original (yes/no)
    String(r[3] || "کافه").trim(),                                             // 4. Owener (string)
    String(r[4] || "نامشخص").trim(),                                           // 5. Position (string)
    String(r[5] || "استراتژی").trim(),                                         // 6. Genre (string)
    Math.max(0, Math.round(Number(r[6] || 0))),                                // 7. total playtime (minute)
    Math.max(0, parseInt(r[7], 10) || 0),                                      // 8. session count (int)
    String(r[8] || "no").toLowerCase() === "yes" ? "yes" : "no"                // 9. is playing (yes/no)
  ];
}

function jsonResponse(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

/**
 * (اختیاری) تریگر خودکار هنگام ویرایش دستی سلول در Google Sheets توسط کاربر
 * اگر OPTIONAL_BACKEND_WEBHOOK_URL تنظیم شده باشد، بلافاصله تغییر را به سرور اطلاع می‌دهد.
 */
function onEdit(e) {
  if (!OPTIONAL_BACKEND_WEBHOOK_URL) return;
  try {
    const range = e.range;
    if (!range || range.getRow() <= 1) return; // نادیده گرفتن ردیف هدر
    const sheet = range.getSheet();
    const rowIdx = range.getRow();
    const rowValues = sheet.getRange(rowIdx, 1, 1, SHEET_HEADERS.length).getValues()[0];

    UrlFetchApp.fetch(OPTIONAL_BACKEND_WEBHOOK_URL, {
      method: "post",
      contentType: "application/json",
      payload: JSON.stringify({
        event: "onEdit",
        sheet_name: sheet.getName(),
        row_index: rowIdx,
        row: rowValues
      }),
      muteHttpExceptions: true
    });
  } catch (err) {
    Logger.log("Webhook notification skipped: " + err);
  }
}
