/**
 * Nightly backup of the Station Leads Google Sheet (BLUEPRINT_V3.md 7.9).
 *
 * Install: open the Sheet > Extensions > Apps Script, paste this file, run installNightlyTrigger() once.
 * It runs as the Sheet's owner. No app secrets, no paid service. No email address or Sheet ID is written here:
 * the Sheet is the one this script is attached to, and errors go to the owner's own account.
 */
var BACKUP_FOLDER = 'Station Leads backups';
var KEEP_NEWEST = 30;

/** Copies the whole Sheet into the backups folder, trims old copies to the Trash, and notes the time on the Backup tab. */
function backupNow() {
  try {
    var book = SpreadsheetApp.getActiveSpreadsheet();
    var folder = backupFolder_();
    var tz = book.getSpreadsheetTimeZone();
    var day = Utilities.formatDate(new Date(), tz, 'yyyy-MM-dd');
    var name = book.getName() + ' backup ' + day;   // named after its own Sheet, so a test Sheet and the live Sheet can share the folder
    var copy = DriveApp.getFileById(book.getId()).makeCopy(name, folder);
    trimOld_(folder, book.getName());
    // Written only after the copy exists, so the app can trust it: the time of the last good copy.
    var tab = book.getSheetByName('Backup') || book.insertSheet('Backup');
    tab.getRange('A1:B1').setNumberFormat('@').setValues([['Last backup', Utilities.formatDate(new Date(), tz, "yyyy-MM-dd'T'HH:mm:ss")]]);
    return copy.getName();
  } catch (error) {
    MailApp.sendEmail(Session.getEffectiveUser().getEmail(), 'Station Leads backup failed', String(error && error.stack || error));
    throw error;
  }
}

/** Run once. Makes one daily trigger at about 2 am and removes any duplicate. */
function installNightlyTrigger() {
  var found = ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === 'backupNow'; });
  found.forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('backupNow').timeBased().everyDays(1).atHour(2).create();
}

function backupFolder_() {
  var folders = DriveApp.getFoldersByName(BACKUP_FOLDER);
  return folders.hasNext() ? folders.next() : DriveApp.createFolder(BACKUP_FOLDER);
}

/** Keeps the newest KEEP_NEWEST copies of THIS Sheet only (names "<Sheet name> backup YYYY-MM-DD"). Older ones go to the Trash (never deleted outright). */
function trimOld_(folder, sheetName) {
  var mine = new RegExp('^' + sheetName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' backup \\d{4}-\\d{2}-\\d{2}$');
  var files = [];
  var it = folder.getFiles();
  while (it.hasNext()) {
    var f = it.next();
    if (mine.test(f.getName())) files.push(f);
  }
  files.sort(function (a, b) { return b.getName() < a.getName() ? -1 : (b.getName() > a.getName() ? 1 : 0); });   // newest date first
  files.slice(KEEP_NEWEST).forEach(function (f) { f.setTrashed(true); });
}