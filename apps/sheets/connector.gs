/*
  __GYM__ - Google Sheet connector
  This script only writes data into this sheet. Do not share it with anyone: it contains your secret key.
  Steps: Settings > Integrations > Google Sheet.
*/
var SECRET = '__SECRET__';

function doGet() {
  return ContentService.createTextOutput('The connector is running. Now press "Save and test" in Settings.');
}

function doPost(e) {
  var out;
  try {
    var req = JSON.parse(e.postData.contents);
    if (req.secret !== SECRET) throw new Error('Secret key does not match - copy the script again from Settings');
    var lock = LockService.getScriptLock();
    lock.waitLock(30000);
    try {
      out = handle(SpreadsheetApp.getActiveSpreadsheet(), req);
    } finally {
      lock.releaseLock();
    }
    out.ok = true;
  } catch (err) {
    out = {ok: false, error: String((err && err.message) || err)};
  }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

// Text that starts with = + - @ would run as a formula. A leading apostrophe keeps it plain text.
function safe(value) {
  if (typeof value === 'string' && /^[=+\-@]/.test(value)) return "'" + value;
  return value;
}

function tabOf(ss, name) {
  var sheet = ss.getSheetByName(name);
  if (!sheet) throw new Error('Tab not found: ' + name);
  return sheet;
}

function putRow(sheet, rowNumber, cells) {
  sheet.getRange(rowNumber, 1, 1, cells.length).setValues([cells.map(safe)]);
}

function handle(ss, r) {
  var sheet;
  switch (r.action) {
    case 'info':
      return {
        title: ss.getName(),
        tabs: ss.getSheets().map(function (s) { return {title: s.getName(), id: s.getSheetId()}; })
      };
    case 'ensure_tab':
      sheet = ss.getSheetByName(r.tab);
      if (!sheet) {
        sheet = ss.insertSheet(r.tab);
        sheet.setFrozenRows(1);
      }
      if (r.headers) putRow(sheet, 1, r.headers);
      return {id: sheet.getSheetId()};
    case 'keys':
      sheet = tabOf(ss, r.tab);
      var map = {}, last = sheet.getLastRow();
      if (last > 1) {
        sheet.getRange(2, 1, last - 1, 1).getValues().forEach(function (row, i) {
          if (row[0] !== '') map[String(row[0])] = i + 2;
        });
      }
      return {keys: map};
    case 'write':
      sheet = tabOf(ss, r.tab);
      Object.keys(r.rows).forEach(function (n) { putRow(sheet, Number(n), r.rows[n]); });
      return {};
    case 'append':
      sheet = tabOf(ss, r.tab);
      var width = Math.max.apply(null, r.rows.map(function (row) { return row.length; }));
      var data = r.rows.map(function (row) {
        var cells = row.map(safe);
        while (cells.length < width) cells.push('');
        return cells;
      });
      sheet.getRange(sheet.getLastRow() + 1, 1, data.length, width).setValues(data);
      return {};
    case 'delete_rows':
      var target = ss.getSheets().filter(function (s) { return s.getSheetId() === r.sheet_id; })[0];
      if (!target) throw new Error('Sheet id not found');
      r.numbers.slice().sort(function (a, b) { return b - a; }).forEach(function (n) { target.deleteRow(n); });
      return {};
    default:
      throw new Error('Unknown action: ' + r.action);
  }
}
