"""Backup and restore (⋯ › Backup and restore, and the same two controls under Find leads › My calling list). Moved as is: nothing new is saved."""
import json

import streamlit as st

import sheet_copy
import suite_model
from storage import missing_backup_events


def render_backup(events, store):
    kind, text = sheet_copy.backup_line(store, suite_model.now().replace(tzinfo=None))    # nothing at all on a local preview
    if kind == "warn":
        st.warning(text)
    elif kind:
        st.caption(text)
    st.download_button("Download complete history backup", json.dumps(events, indent=2), "prospect-history-backup.json", "application/json")
    with st.expander("Restore a history backup"):
        backup = st.file_uploader("History backup JSON", type=["json"], key="restore-history")
        if backup:
            try:
                missing = missing_backup_events(json.loads(backup.getvalue()), events)
                st.caption(f"{len(missing)} history entries to restore. Existing saves are retained; repeated restores skip entries already present.")
                if missing and st.button("Restore missing history"):
                    store.append_many(missing)
                    note = ""
                    try:     # today's list may have been frozen before these tallies and notes were here
                        import desk_v3
                        stamp = suite_model.now()
                        note = desk_v3.rebuild_after_restore(store, stamp.date(), stamp)
                    except Exception:
                        note = "Today's list could not be rebuilt just now. Use ⋯ › Rebuild today's list on the Calling desk."
                    sheet_copy.request(store, suite_model.now().date())
                    st.session_state.flash = " ".join(["History restored.", note]).strip()
                    st.session_state.desk_board_dirty = True
                    st.rerun()
            except (ValueError, TypeError, KeyError):
                st.error("This backup is invalid or conflicts with saved history. No further entries were restored.")
            except Exception:
                st.error("Restore did not finish. Retry the same backup to continue safely.")
