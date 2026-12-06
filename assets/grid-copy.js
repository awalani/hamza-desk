function installGridCopy(api, toolbar) {
    const container = toolbar.closest('#gridContainer');
    const picks = new Map();
    const selectionKey = (row, column) => JSON.stringify([row, column]);
    const excluded = column => column.startsWith('_') || column === 'Save';
    const interactive = 'input, textarea, select, button, a, [contenteditable="true"], .ag-cell-inline-editing';

    function updateHighlights() {
        for (const cell of container.querySelectorAll('.ag-cell[col-id]')) {
            const row = cell.closest('[row-id]')?.getAttribute('row-id');
            const column = cell.getAttribute('col-id');
            cell.classList.toggle('broker-copy-selected', picks.has(selectionKey(row, column)));
        }
    }

    function cellAt(rowIndex, column) {
        const node = api.getDisplayedRowAtIndex(rowIndex);
        return node?.data && !excluded(column) ? {node, column} : null;
    }

    function copyText() {
        const columns = api.getAllDisplayedColumns().map(col => col.getColId()).filter(col => !excluded(col));
        const rows = [];
        if (picks.size) {
            for (let index = 0; index < api.getDisplayedRowCount(); index++) {
                const node = api.getDisplayedRowAtIndex(index);
                if (!node?.data) continue;
                const picked = columns.filter(col => picks.has(selectionKey(node.id, col)));
                if (picked.length) rows.push({node, picked});
            }
        }
        if (!rows.length && !picks.size) {
            const focused = api.getFocusedCell();
            const cell = focused && !focused.rowPinned && cellAt(focused.rowIndex, focused.column.getColId());
            if (cell) rows.push({node: cell.node, picked: [cell.column]});
        }
        if (!rows.length) return null;
        const included = new Set(rows.flatMap(row => row.picked));
        const ordered = columns.filter(col => included.has(col));
        return rows.map(row => ordered.map(column => {
            if (!row.picked.includes(column)) return '';
            const value = String(row.node.data[column] ?? '').replace(/[\t\r\n]+/g, ' ');
            const looksLikeFormula = /^\s*[=+@-]/.test(value);
            const phoneDigits = /phone|number/i.test(column) && /^\d+$/.test(value);
            return looksLikeFormula || phoneDigits ? "'" + value : value;
        }).join('\t')).join('\n');
    }

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'toolbar-button broker-copy-button';
    button.title = 'Copy selected cells or the focused cell (Ctrl+C / ⌘+C)';
    button.setAttribute('aria-label', 'Copy selected cells');
    button.textContent = 'Copy';
    const status = document.createElement('span');
    status.className = 'broker-copy-status';
    status.setAttribute('role', 'status');
    toolbar.append(button, status);

    function announce(message) {
        status.textContent = message;
        clearTimeout(announce.timer);
        announce.timer = setTimeout(() => { status.textContent = ''; }, 2600);
    }

    function copyFallback(value) {
        const input = document.createElement('textarea');
        input.value = value;
        input.readOnly = true;
        input.className = 'broker-copy-fallback';
        input.setAttribute('aria-label', 'Excel data. Press Ctrl+C or Command+C to copy.');
        container.append(input);
        input.focus({preventScroll: true});
        input.select();
        let copied = false;
        try { copied = document.execCommand('copy'); } catch { /* Show the selected text below. */ }
        if (copied) {
            input.remove();
            announce('Copied');
        } else {
            input.classList.add('broker-copy-fallback-visible');
            input.select();
            announce('Press Ctrl+C or ⌘+C');
            input.addEventListener('blur', () => input.remove(), {once: true});
            input.addEventListener('keydown', event => {
                if (event.key === 'Escape') input.remove();
            });
        }
    }

    function copy() {
        const value = copyText();
        if (value === null) { announce('Choose a cell first'); return; }
        if (navigator.clipboard?.writeText && document.featurePolicy?.allowsFeature('clipboard-write') !== false) {
            navigator.clipboard.writeText(value).then(() => announce('Copied'), () => copyFallback(value));
        } else {
            copyFallback(value);
        }
    }

    button.addEventListener('click', copy);
    container.addEventListener('click', event => {
        const cell = event.target.closest('.ag-cell[col-id]');
        if (!cell || event.target.closest(interactive)) return;
        if (!(event.ctrlKey || event.metaKey)) {
            if (picks.size) { picks.clear(); updateHighlights(); }
            return;
        }
        const rowIndex = cell.closest('[row-index]')?.getAttribute('row-index');
        if (rowIndex == null || !/^\d+$/.test(rowIndex)) return;
        const current = cellAt(Number(rowIndex), cell.getAttribute('col-id'));
        if (!current) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        const key = selectionKey(current.node.id, current.column);
        if (picks.has(key)) picks.delete(key);
        else picks.set(key, true);
        updateHighlights();
        cell.focus({preventScroll: true});
        announce(`${picks.size} selected`);
    }, true);
    function handleKey(event) {
        if (!event.target.closest('.ag-root-wrapper') || event.target.closest(interactive)) return;
        if (event.key === 'Escape' && picks.size) { picks.clear(); updateHighlights(); }
        if (!(event.ctrlKey || event.metaKey) || (event.code !== 'KeyC' && event.key.toLowerCase() !== 'c')) return;
        if (copyText() === null) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        copy();
    }
    function handleNativeCopy(event) {
        const active = document.activeElement;
        if (!active?.closest('.ag-root-wrapper') || !container.contains(active) || active.closest(interactive)) return;
        const value = copyText();
        if (value === null || !event.clipboardData) return;
        event.clipboardData.setData('text/plain', value);
        event.preventDefault();
        announce('Copied');
    }
    container.addEventListener('keydown', handleKey, true);
    document.addEventListener('copy', handleNativeCopy, true);
    api.addEventListener('gridPreDestroyed', () => document.removeEventListener('copy', handleNativeCopy, true));

    api.addEventListener('rowDataUpdated', () => { picks.clear(); updateHighlights(); });
    const viewport = container.querySelector('.ag-root-wrapper');
    if (viewport) {
        const observer = new MutationObserver(() => { if (picks.size) updateHighlights(); });
        observer.observe(viewport, {childList: true, subtree: true});
        api.addEventListener('gridPreDestroyed', () => observer.disconnect());
    }
}
