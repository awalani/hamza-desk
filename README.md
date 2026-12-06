# Station Prospects

A single-user Streamlit app for researching fuel facilities, reviewing ownership evidence, and maintaining a calling list. A fuel registration is not proof of a retail station, real-estate ownership, or willingness to sell.

Search by state and city or county. Results show operator and property owner information, available public business contacts, known station counts, Google Maps links, and a Save button per row. Saved notes, statuses, follow-up dates and confirmed phone numbers are stored separately from source refreshes.

## Current coverage

Harris County, Texas has working TCEQ, active sales-tax permit and appraisal-record matching. The bundled refresh contains 109 matched station records across 12 permit cities. Portfolio counts use statewide Texas fuel records, with explicitly dated reviews for certain related companies. These are prospect candidates, not confirmed willing sellers. Public contact numbers are not verified owner cell numbers.

Fuel inventories are connected for Texas, Tennessee, Georgia, Arizona, New Mexico, Oklahoma, Arkansas, Louisiana, Alabama and Mississippi. Tennessee contributes 4,697 currently active facilities with in-use tanks and registered tank-owner names. Owner counts are calculated across the state's imported facility list. A free Census batch lookup resolved counties for 4,153 records; the remaining 544 are still searchable by city. The Tennessee source workbook is monthly and lists active UST facilities, not verified operating gas stations.

Automated property/business matching is still limited to Harris County, Texas. For other connected states, Coverage & setup can import official CSV or Excel owner/permit exports, match exact normalized address and city, skip ambiguous locations, and save likely matches with the source link and match basis. Registered tank owners remain separate from landowners and permittees. Related LLCs are not treated as common control without evidence. Saving a website alone does not enable an automatic feed.

Search applies across all imported records in the selected location before pagination. Download all results exports that full filtered search; Download displayed page exports only the current page. Reported non-retail sites are excluded by default; unknown retail types remain labeled as unknown. Unsupported filters are disabled with an explanation.

Counts identify their role: registered operator, tank owner, or permittee. They are statewide registration counts, not proof of a complete physical-station portfolio or common control across LLCs. Georgia facility-contact names and organizations are labeled as regulatory contacts and do not establish ownership.

The calling view includes Person / company role, Cell number, Activity, and UST installation dates. Texas imports named owner/operator regulatory contacts; their titles are source-reported and do not establish beneficial ownership. Installation dates are imported from Texas UST records and Georgia/Mississippi tank exports, preserving multiple tank dates and tank statuses in Source details. Dates may be estimated by the source. Missing fields stay unavailable. Activity describes regulatory records, not observed operation; current imports focus on active/in-use sites and do not provide comprehensive inactive coverage.

Open one record → Add or update a person and public phone saves a named person's company, role, source, evidence label, phone type and phone source to persistent history. Only explicitly sourced mobile numbers appear in Cell number. Office/unknown numbers remain separate. Verified in cited record is the user's evidence review, not independent automated ownership verification. Company principals and cell numbers are not automatically researched across all states. Person evidence is facility-specific and does not infer common control across LLCs.

## Hosting and saving

Deploy `app.py` through Streamlit using this repository. Configure a private Google Sheet and app password using Streamlit Secrets. The app will not run hosted with unconfigured persistence. Do not commit credentials or calling-list history.

See [SETUP.md](SETUP.md) for account setup, local preview, history backups and restoration, and [AUDIT.md](AUDIT.md) for the consolidated audit. Weekly fuel refreshes and monthly Harris matching retain prior datasets if validation fails. Each state is isolated so one damaged snapshot does not disable the other states. Source-refresh jobs do not use Google credentials or calling-list notes.

## Checks

Install `requirements.txt` and pytest, then run `python -m pytest tests -q`. Google Sheets credential authorization and deployed persistence require a separate end-to-end check with the user's private Sheet.
