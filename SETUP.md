# Station Prospects

A single-user Streamlit app for identifying owners to approach about selling gas-station real estate and the operating business. No Supabase and no AI subscription is required to run the app.

## What is implemented

- State â†’ city/county â†’ Find prospects.
- Conservative evidence-based screen, deduplicated by facility and operator.
- Same-entity portfolio counts computed from statewide source data before filtering by location; explicitly reviewed related-company links can extend a group.
- Property owners remain distinct from operators and contacts. Shared names alone do not merge groups.
- Contact details and roles where available, known portfolio size, source links and dates.
- New / Saved / Contacted / Interested / Follow up / Buyer only / Not interested / Dismissed.
- Persistent notes, dates, and manually confirmed or CoStar numbers.
- CSV calling lists with spreadsheet-formula protection.
- Append-only Google Sheets activity history, downloadable backups and safe backup restoration.
- Explicit local-preview storage; remote failures never silently switch storage.
- Ten-state source directory; add-a-state/source workflow opens an official-site web search, saves an official source URL, and labels it pending connection.
- A validated prepared-record importer for small imports; larger datasets use the validated data/dataset.json bundle.
- A tested Harris County download-and-match pipeline and a prepared monthly GitHub refresh workflow.

## Actual data coverage â€” read before deployment

The bundled data contains real Houston/Harris County record matches produced during the research on October 19, 2026. It is a snapshot, not a live nationwide search. Only Texas â†’ Houston/Harris currently has qualifying data. Texas is not fully covered statewide for property matching.

The ten configured states are Texas, Tennessee, Georgia, Arizona, New Mexico, Oklahoma, Arkansas, Louisiana, Alabama and Mississippi. Fuel inventories are connected for all ten. Tennessee's monthly workbook contributes 4,697 active facilities with in-use tanks; a free Census lookup resolved counties for 4,153. Full automated property/business matching remains limited to the Harris County Texas dataset. Coverage & setup distinguishes fuel availability, role names, contacts, and matched ownership. Simply saving a website does not enable its data. The public owner/business export workflow can match official CSV or Excel files by address; all cross-source matches are labeled likely and require review.

The app cannot infer that a station owner is willing to sell. It does not call, email, use CoStar automatically, examine deeds or sign into county websites. Current TCEQ activity plus an active permit is a public-record signal, not a site visit.

Entity-only counts are lower bounds and may omit other LLCs. Corporate affiliation for the bundled prospects is unverified; no known chain affiliation was identified in the records reviewed. Unknown affiliation is not affirmative proof of independence. The five researched contacts have management information; the other matches may only have regulatory contacts. The app displays that distinction.

## Run on this computer

Install Python 3.11 or newer. In this folder:

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:PROSPECT_STORAGE = 'local'
.venv/Scripts/python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Local mode stores data in local-data/activity.sqlite. Keep this file backed up. Local mode is for one computer and must not be used as hosted persistence.

## One-time Google Sheets setup

1. Use a Google Cloud project, enable the Google Sheets API, create a service account and its JSON credential.
2. Create a private, empty Google Sheet. Share it with the service account's email as Editor. Do not publish it or make it public.
3. Copy .streamlit/secrets.example.toml into Streamlit's private Secrets settings. Set a strong unique access_password, spreadsheet_id and the service-account values. The app creates an Activity worksheet.
4. Use storage_mode = "google_sheets". The app requires its password when hosted. Enable Streamlit's private app access as well.

Store credentials only in Streamlit Secrets. Never commit them or upload them to this chat. The app requests Sheets access only to the spreadsheets shared with the service account. It does not require broad access to your personal Drive.

Every successful Save appends an event in Activity. Notes are not overwritten by source refreshes. Retries use a stable event ID to avoid duplicate saves. The user should wait for the save confirmation before closing the app. Do not hand-edit Activity columns or delete events; use the app to change statuses. The app is explicitly designed for one active user.

Download complete history backups from My calling list and store them in Drive. Use Restore a history backup on that tab to restore missing entries to a connected store. Existing entries are retained, repeated restores skip duplicates, and old notes cannot replace newer edits. The whole backup is validated before writes; retry an interrupted restore with the same file. Legacy batch/correction events, if present, require assisted recovery. Automated independent backup scheduling has not been configured.

## Automatic nightly backup of the Sheet (free, takes 5 minutes)

The app already lets you download a backup by hand. This adds an automatic copy of the whole Sheet every night, kept in your own Google Drive. Nothing is paid and no app secret is used.

1. Open the Google Sheet, then Extensions > Apps Script. Delete the starter code and paste in everything from `scripts/nightly-sheet-backup.gs`. Press Save.
2. In the function list at the top choose `backupNow` and press Run. Allow the permissions it asks for (your own Drive and your own email). Check that a folder "Station Leads backups" now holds "<your Sheet's name> backup <today>" (several Sheets can share the folder; each trims only its own copies), and that the Sheet has a new tab named `Backup`.
3. Choose `installNightlyTrigger` and press Run once. It sets one daily run at about 2 am (running it again never makes a second one).
4. In the app, open the ⋯ menu, then Backup and restore. It shows "Last automatic backup: <date>". If the last backup is more than 2 days old, or the Backup tab is missing, it shows "Automatic backup is not running" in amber. The newest 30 copies are kept; older ones go to your Drive Trash. If a backup fails, Google emails you the error.

## Brokerage Suite reminders

Today, tasks, contacts, and deal history use the existing private Activity sheet and the same history backup under Station Leads → My calling list. Tasks use Arizona time year-round. Existing dated calling-list follow-ups appear in Today and can be scheduled or marked done without editing the original prospect notes.

Station Leads opens after sign-in. Today appears as a short popup with a Skip to Station Leads button, and can be reopened from the top of the app. Dashboard reads saved calls, prospects, task completions and deals for the selected day, week, month or custom range. The heat map groups activity by the Arizona time it was saved. The pipeline shows the last recorded stage for each deal as of the selected end date.

In-app reminders work immediately. Apple Calendar accepts the calendar file on each task. Apple Reminders uses the one-time Shortcut setup in Tasks & calendar → Reminder settings, then requires a tap per reminder. Imported Apple copies are managed on the device.

For automatic Google Calendar alerts, enable the Google Calendar API and authorize a Google OAuth client as Hamza with offline access to the Calendar Events scope (`https://www.googleapis.com/auth/calendar.events`). Use a private calendar Hamza owns. Add a separate `[broker_google_calendar]` section to the app’s Streamlit Secrets with `client_id`, `client_secret`, `refresh_token` and optionally `calendar_id` (defaults to `primary`). Select Google Calendar on a test task and confirm the notification on Hamza’s phone. Calendar events include the task title and link. Completing a task or switching it away from Google clears its Google alert. Failed updates can be retried in Today. Never commit calendar credentials.

## Nearby stations and sales

Open a Station Leads prospect, expand Broker research, and switch on Nearby stations & sales. Choose a radius and switch between Nearby stations and Sales & transfers. Distances use the imported state's mapped sites and are approximate straight-line distances. If the subject has no reliable point, the app can show same-city sites with a blank distance. Search results and CSV exports identify which source supports each field. Broker-entered evidence requires a source link and is included in the existing private history backup.

Compact extracts live under `data/comps` in GitHub. Streamlit opens only the selected state's comp files when the comp table is requested. Run `scripts/update_comp_locations.py` outside Streamlit to add Census coordinates, `scripts/update_comp_equipment.py --cache local-data/comp-downloads AZ MS GA TX OK NM` for published state coordinates and equipment, and `scripts/update_comp_counties.py` for DeKalb and DeSoto parcels. Run `scripts/update_comp_properties.py --downloads local-data/comp-downloads` after downloading the official county files. Use HCAD's Real_acct_owner and Real_building_land archives as `harris-property.zip` and `harris-buildings.zip`, and Maricopa's Secured Master and Sales Affidavits as `secured.zip` and `affidavits.zip`. Publish the compact outputs only. The full source archives stay in ignored local storage.

## GitHub and Streamlit deployment

1. Create a private GitHub repository and upload the contents of this folder. Ignore local-data, secrets and virtual environments.
2. Create a Streamlit Community Cloud app pointing to app.py.
3. Paste the private secrets in Streamlit's settings. Keep app access private.
4. Confirm a test Save from the deployed URL, close/reopen the app and verify that the saved note is still present in the Sheet.

This installation is deployed at https://awalani-station-prospects.streamlit.app/ from the private awalani/station-prospects repository. Private Streamlit access and an app password are configured. Google Sheets authentication, header initialization, and a real hosted row Save were verified. The saved prospect appeared in My calling list and in the Sheet; its original New status was restored afterward through the append-only history. No test events were deleted. Other deployments still require their own account setup and end-to-end check.

The locally prepared connection certificate expires on October 20, 2027 UTC (October 19 in Arizona). Renew the credential before October 19, 2027 and replace it in Streamlit Secrets. The private key is outside this repository; never add it to GitHub or the application ZIP. Both unusable download keys were removed.

## Updating source data

Keep raw downloads outside GitHub. Run `python scripts/update_data.py --download-dir raw` from this folder to download official statewide TCEQ extracts, the current annual HCAD archive and Harris County active gas-station permits. The refresh joins address, ZIP, operator identity and property ownership, counts Texas active facilities before filtering geography, and rejects ambiguous multiple qualifying parcels. It publishes data/dataset.json atomically only after validation. Failures retain the previous dataset. Saved history stays in the private Sheet or local database, separately.

The GitHub workflow in .github/workflows/refresh-texas.yml runs monthly and can be run manually from Actions after uploading this folder as the repository root. Enable Actions and workflow write permissions as needed. This schedule is prepared, not running until the repository exists. A failed source download does not publish partial results. Streamlit uses data/dataset.json when present, with prospects.json and evidence.json as the initial fallback. Review source retrieval dates in Coverage & setup. A processing date is not a source publication date.

scripts/refresh_texas.py performs the matching from downloaded snapshots. The optional --use-existing-raw flag on update_data.py is for development: it still retrieves live permits but clearly marks fuel/property snapshots as reused. Fresh downloads are the default. City uses the permit outlet city, not municipal boundary GIS. Matching coverage is Harris County only. Public regulatory contact numbers are not verified owner cell numbers. Reviewed management and related-company annotations carry their review date and are not automatically reverified. Counts are known registered facilities, not proof of an owner's entire portfolio; corporate chains and connected companies still require evidence review. Government records cannot establish willingness to sell.

For a new state, identify and test fuel, active business/operator, and county real-property sources. Map each to the same schema; join using source IDs where available and unambiguous normalized addresses; retain all sources and dates. Tank owners must not be assumed to own real estate. A name or mailbox match cannot be treated as proven common control. Business rules exclude incomplete ownership records from the search.

Run `python -m pytest tests` before deployment. Tests cover filtering, grouping, duplicate handling, persistence, export safety and the Streamlit UI. Google write testing requires your own private Sheet.

## Table workflow

Search results and the calling list use an editable table. Each row has its own Save button. Editable cells accept status, notes, follow-up date (MM/DD/YYYY) and confirmed phone edits. Editing alone does not save; click that row’s Save button. Other drafts stay unsaved and are lost when the browser closes. Saving a previously new row moves it to Saved unless another status was chosen.

Matched records are displayed in a second table, including the specific TCEQ facility/customer IDs, permit taxpayer/outlet numbers and HCAD property accounts. Generic source links are explicitly labeled dataset download pages.
# Multi-state fuel inventory

The Find view searches imported fuel facilities independently of verified seller screening.
Select All imported fuel sites to inspect available registrations; select Matched property + business for the existing conservative 1–5-site ownership screen.
Tank owners, registered operators, and property owners are separate columns. Unknown fields remain unknown. A one-site count is a lower bound for a registered entity, not proof of a single-unit operator or common control across LLCs.

`python scripts/update_fuel.py --cache raw/fuel` refreshes the tested state adapters. Each state publishes its own compressed `data/fuel/STATE.json.gz` snapshot atomically. Failed downloads and unexpected count drops retain that state's last good snapshot. `data/fuel/refresh.json` records success or failure. Conflicting addresses and incomplete identities are omitted and counted in snapshot quality metadata.

GitHub Actions refreshes fuel inventory every Monday at 11:00 UTC and can also be run manually. The separate monthly Harris County ownership refresh remains in place. Google Sheets stores your activity history, not the statewide fuel inventories. No Google credentials are required by public-data refresh jobs.

Inventory limitations: government tank registrations can include non-retail sites and do not establish today's physical operation. Alabama facilities are cross-referenced to in-effect permits reporting in-use USTs; permittees are labeled separately from owners and operators. Louisiana certificate records retain the fiscal year and do not prove operation. Retail type is reported only where supported by a source field. Property/business ownership matching outside the existing Harris County dataset is not automated; the public export importer helps connect official county/state CSV or Excel files when available. Tennessee's monthly facility workbook can intermittently return HTTP 403; failed refreshes retain the last complete snapshot. Tennessee parcel downloads are offered by county, and the Comptroller says they are not available as recurring automated extracts.

## Connect public property and business exports

For a state with an official CSV or Excel export, open Coverage & setup → Connect a public owner or business export. Download the export from the official government site, select the state and record type, enter the source webpage, upload the file, and confirm the address, city, name, optional ZIP, and optional parcel/permit columns. The app previews matches before saving. It requires exact normalized address and city; ZIP raises the match basis. Ambiguous/repeated locations are skipped. Saved property owners and permittees remain separate, links and match basis are kept in your private Sheet, and every cross-source match is marked likely.

Use one city or county export at a time. CSV and Excel files up to 50 MB are supported; at most 150 matched facilities are saved per upload. Larger exports should be filtered before upload. A successful address join is a research lead, not a title commitment, proof of current business operation, common control across LLCs, or willingness to sell. Shapefile archives and sources without a downloadable table are not imported by this workflow. Tennessee parcel files are distributed by county and are not offered as recurring automated downloads by the Comptroller; see the [official parcel data page](https://comptroller.tn.gov/office-functions/pa/gisredistricting/redistricting-and-land-use-maps/parcel-data.html).

