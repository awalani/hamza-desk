# Consolidated app audit — October 19, 2026

The app has 53,979 imported fuel-facility records across ten states and a separate Harris County ownership-matching dataset. It is a research and calling-list tool; only Harris County has an automated fuel, business-permit, and property-owner match pipeline. The app now accepts official CSV/Excel owner or permit exports for exact-address matching across connected states. Such matches are labeled likely and saved in the private activity sheet.

## Fixed in this release

| Issue | Correction |
|---|---|
| Unknown Georgia fields produced zero results | Unsupported filters are disabled and explained; location changes do not carry incompatible filters. The number of source facilities is visible before filtering. |
| Tank-owner counts could look like operator portfolios | Operator, tank-owner and permittee counts are calculated separately. The table identifies which role each count represents. Same-name links remain possible connections, not verified common control. |
| Facility names appeared under a company heading | The table identifies whether a party is an operator, tank owner, permittee, or only a station name. Unknown affiliation does not imply independence. |
| Industrial and fleet facilities mixed into station searches | Reported non-retail facilities are excluded by default. Unknown types remain explicitly unconfirmed. |
| Georgia facility contacts were omitted | The separate official contact file is now imported. There are contact names for 8,404 Georgia facilities, including 443 Atlanta facilities. Contacts and their organizations are not labeled as owners or operators. The contact-file date is separate from the facility-file date. |
| County names could split on accents or be confused with cities | Doña Ana and Dona Ana match; county selections display County or Parish. Houston County remains distinct from Houston city. |
| Searching/filtering a page could miss later records | A search field searches the full selected area before pagination. Table-column filters are explicitly limited to the displayed page. |
| Downloads could silently contain only 200 rows | Full search-result and full calling-list downloads are separate from the displayed-page download. |
| Confirmed phone numbers did not replace the displayed source number | Your confirmed number is shown first, with the public source number retained separately. Incomplete source numbers are flagged rather than guessed. |
| Saved items could not return to New | Existing saved/contacted items can be reset to New. Clicking Save on a genuinely new row still saves it. |
| Source removal could leave a saved item without an address | New saves keep a location snapshot. A removed source record is labeled as an older saved snapshot, and its notes/status remain available. Older saves without snapshots retain their existing history. |
| An older draft could overwrite a newer save from another view | Drafts are checked against the saved revision. Older drafts are retained for recovery and are not applied over a newer saved version. |
| Re-imports/corrections could display obsolete matched evidence | State imports clear superseded evidence; corrections stop displaying the prior source row as current proof. |
| Malformed flags or small group counts could evade screening | Imports enforce real booleans, consistent counts, valid contact types and people records. Screening does not let a smaller group count hide a larger entity count. |
| One damaged state file could stop the app | Snapshots are validated independently; other states and saved history remain available. Corrupt matched evidence is not silently replaced with older proof. |
| Partial/changed public downloads could overwrite good records | GIS IDs and chunk lengths, Louisiana export totals, state counts and substantial losses of contact/owner fields are checked before publication. Empty or sharply reduced Harris matches are rejected. |
| Backup restore omitted earlier event types | Valid batch and correction events are supported; conflicting retry IDs and invalid dates are rejected. |
| Source coverage was overstated in documentation | The app and documentation distinguish fuel records, available role/contact fields, and actual ownership matches. One explicitly out-of-state Georgia facility was removed. |
| Tennessee was missing from the starting states | Added a monthly TDEC facility workbook import for 4,697 active sites with in-use tanks. It includes registered tank-owner names and IDs; the app counts distinct facilities by owner statewide. The free Census batch geocoder assigned counties to 4,153 records across all 95 counties; 544 unmatched records remain available by city and are excluded from county results. The geocoder labels exact and non-exact address matches separately. |
| Other states had no way to use exported assessor or permit data | Added a CSV/Excel matching workflow for official public owner and permit files. It matches normalized address and city, uses ZIP where available, skips ambiguous locations, keeps landowners separate from permittees, and labels all joins as likely with their match basis. Matches persist in the user's private activity sheet. |

## Validation

Automated checks cover every published state snapshot; real searches in Dallas, Nashville, Atlanta, Phoenix, Albuquerque, Oklahoma City, Little Rock, Baton Rouge, Birmingham and Jackson; changing between supported/unsupported filters; accents; operator/owner counts; global searches; saved phones/statuses/snapshots; restore/retry safety; and damaged or incomplete source data. The same checks now run on GitHub for repository changes.

## Data work that remains

- Tennessee's TDEC workbook is imported, but its direct download can return intermittent HTTP 403 responses. The refresh preserves the last complete snapshot when this happens. Parcel downloads are offered by county, and the Comptroller does not offer recurring automated extracts.
- Property-and-business ownership matching is still limited to the Harris County dataset. The remaining fuel records are research leads.
- Related LLC control and cross-state corporate affiliation are not researched across the full inventory. A registered tank-owner count is not a verified multi-state operating portfolio, and a one-site registration count does not prove a single-unit operator.
- Several state files do not identify retail type or operators. Georgia's contact file supplies regulatory contacts, not verified beneficial owners or phone numbers. Its [official source page](https://epd.georgia.gov/ust-data-and-reporting) dates the facility report September 2026 and contacts March 2026. Tennessee's monthly facility sheet supplies tank-owner details, not business operators or landowners.
- Public contact details can be old and can belong to a regulatory contact, permittee, facility or tank owner. They are not verified owner cell numbers.
- Registration activity and certificates do not establish today's physical operation, current title, or willingness to sell.

The Coverage table shows what each state actually supplies. Missing evidence is shown as missing; it is not replaced with an AI guess.
