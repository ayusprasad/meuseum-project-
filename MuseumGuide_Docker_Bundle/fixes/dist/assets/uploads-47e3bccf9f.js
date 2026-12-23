import { r as React, L as Link } from './index-EerCaxE5-47e3bccf9f.js';
import { Icon, QRActions } from './gallery-47e3bccf9f.js';
const pageSize = 10;
const dateFormat = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
const filters = ['All', 'Published', 'Pending', 'Unpublished', 'Duplicates', 'Rejected', 'Deleted', 'Other'];
// A duplicate can refer to another curator's original. Only the original
// upload row owns a document, its downloadable PDF and publication controls.
function describe(item, manager) {
    const id = String(item.artifact_id || '');
    const status = String(item.status || '').toUpperCase();
    const state = item.publication_state;
    const original = ['UNIQUE', 'ADDED'].includes(status);
    const owned = original && /^UPL-\d+$/.test(id);
    const duplicate = status.includes('DUPLICATE');
    let label = 'Unknown', group = 'Other', tone = '';
    if (duplicate) {
        group = 'Duplicates';
        label = status === 'NEAR_DUPLICATE' ? 'Similar file' : status === 'EXACT_DUPLICATE' ? 'Exact duplicate' : 'Duplicate';
        tone = 'warn';
    }
    else if (['REJECTED', 'FAILED', 'ERROR'].includes(status)) {
        label = group = 'Rejected';
        tone = 'bad';
    }
    else if (original) {
        label = ({ published: 'Published', pending: 'Pending', unpublished: 'Unpublished', deleted: 'Deleted', retired: 'Retired' })[state] || 'Uploaded';
        if (filters.includes(label))
            group = label;
        tone = state === 'published' ? 'good' : state === 'pending' ? 'warn' : state === 'deleted' ? 'bad' : '';
    }
    const actions = [];
    if (owned) {
        if (manager && state === 'deleted')
            actions.push('restore');
        if (manager && ['pending', 'unpublished'].includes(state))
            actions.push('approve');
        if (state === 'published')
            actions.push('unpublish');
        if (['pending', 'published', 'unpublished'].includes(state))
            actions.push('delete');
    }
    const canOpen = id && (!id.startsWith('UPL-') || state === 'published') && state !== 'retired';
    const name = item.filename || 'Untitled document';
    const search = [name, id, status, state, item.reason, item.uploader, label].join(' ').toLocaleLowerCase();
    return { item, id, name, label, group, tone, actions, owned, canOpen, search, showUploader: manager };
}
function FileIcon() {
    return React.createElement("svg", { width: "20", height: "20", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.6", strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": "true" },
        React.createElement("path", { d: "M5 4a2 2 0 0 1 2-2h7l5 5v13a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2ZM14 2v6h5M9 12h6M9 16h4" }));
}
const choices = {
    approve: ['Publish', 'Make this artwork visible to visitors.'],
    restore: ['Restore', 'Restore this document and publish the artwork again.'],
    unpublish: ['Unpublish', 'Hide this artwork from visitors. A manager can publish it again.'],
    delete: ['Delete', 'Hide the artwork and mark the document as deleted. A manager can restore it.']
};
function Manage({ row, request, onChanged, close }) {
    const ref = React.useRef(null);
    const [action, setAction] = React.useState('');
    const [busy, setBusy] = React.useState(false);
    const [error, setError] = React.useState('');
    const title = React.useId();
    React.useEffect(() => {
        const dialog = ref.current;
        dialog.showModal();
        return () => dialog.close();
    }, []);
    async function update() {
        if (!row.actions.includes(action) || busy)
            return;
        setBusy(true);
        setError('');
        try {
            await request('/api/curator/uploads/' + encodeURIComponent(row.id) + '/' + action, { method: 'POST' });
        }
        catch (e) {
            setBusy(false);
            setError(e.message || 'Could not update this document. Please try again.');
            return;
        }
        close();
        await onChanged();
    }
    return React.createElement("dialog", { ref: ref, className: "du-dialog", "aria-labelledby": title, onCancel: e => { e.preventDefault(); if (!busy)
            close(); } },
        React.createElement("h2", { id: title }, action ? choices[action][0] + ' document?' : 'Manage document'),
        React.createElement("div", { className: "du-file" },
            React.createElement("span", { className: "du-paper" },
                React.createElement(FileIcon, null)),
            React.createElement("div", null,
                React.createElement("strong", null, row.name),
                React.createElement("small", null,
                    row.id,
                    " \u00B7 ",
                    row.label))),
        action ? React.createElement("p", null, choices[action][1]) : null,
        error && React.createElement("p", { className: "ds-error", role: "alert" }, error),
        React.createElement("div", { className: "ds-actions du-options" },
            React.createElement("button", { type: "button", className: "ds-button", disabled: busy, onClick: close }, "Cancel"),
            action ? React.createElement("button", { type: "button", disabled: busy, onClick: update, className: 'ds-button ds-primary' + (action === 'delete' ? ' du-delete' : '') }, busy ? 'Saving…' : choices[action][0]) : row.actions.map(key => React.createElement("button", { type: "button", key: key, className: 'ds-button' + (key === 'delete' ? ' du-danger' : ''), onClick: () => setAction(key) }, choices[key][0]))));
}
function Download({ id, name }) {
    const [busy, setBusy] = React.useState(false);
    const [failed, setFailed] = React.useState(false);
    async function download() {
        if (busy)
            return;
        setBusy(true);
        setFailed(false);
        try {
            // The JSON client cannot decode a streamed PDF.
            const result = await fetch('/api/curator/uploads/' + encodeURIComponent(id) + '/pdf', { credentials: 'same-origin' });
            if (!result.ok || !result.headers.get('Content-Type')?.startsWith('application/pdf'))
                throw Error();
            const url = URL.createObjectURL(await result.blob());
            const link = document.createElement('a');
            link.href = url;
            link.download = id + '-QR.pdf';
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 30000);
        }
        catch {
            setFailed(true);
        }
        finally {
            setBusy(false);
        }
    }
    return React.createElement(React.Fragment, null,
        React.createElement("button", { type: "button", className: "du-download", "aria-label": 'Download QR PDF for ' + name, disabled: busy, onClick: download },
            React.createElement(Icon, { name: "scan", size: 15 }),
            busy ? 'Saving…' : 'QR PDF'),
        failed && React.createElement("small", { role: "alert", className: "du-danger" }, "PDF unavailable. Try again."));
}
function DocumentRow({ row, manage }) {
    const { item, id, name, label, owned, canOpen, tone, actions } = row;
    // Upload timestamps come from the UTC log and may omit the zone.
    const raw = String(item.created_at || '').replace(' ', 'T');
    const date = new Date(/T/.test(raw) && !/(Z|[+-]\d\d:\d\d)$/.test(raw) ? raw + 'Z' : raw);
    const details = [id, row.showUploader && item.uploader].filter(Boolean).join(' · ');
    return React.createElement("tr", null,
        React.createElement("td", null,
            React.createElement("div", { className: "du-file" },
                React.createElement("span", { className: "du-paper" },
                    React.createElement(FileIcon, null)),
                React.createElement("div", null,
                    React.createElement("strong", null, name),
                    details && React.createElement("small", null, details)))),
        React.createElement("td", { className: "du-date" }, item.created_at && !Number.isNaN(+date)
            ? React.createElement("time", { dateTime: date.toISOString(), title: date.toLocaleString() }, dateFormat.format(date)) : '—'),
        React.createElement("td", { className: "du-status" },
            React.createElement("span", { className: "ds-tag", "data-tone": tone }, label),
            item.reason && React.createElement("small", null, item.reason)),
        React.createElement("td", { className: "du-action-cell" },
            React.createElement("div", { className: "du-links" },
                canOpen && React.createElement(Link, { to: '/artifact/' + encodeURIComponent(id), "aria-label": 'Open ' + name }, "Open"),
                canOpen && React.createElement(QRActions, { id: id }),
                owned && React.createElement(Download, { id: id, name: name }),
                actions.length > 0 && React.createElement("button", { className: "ds-button du-more", type: "button", "aria-haspopup": "dialog", title: "Manage document", "aria-label": 'Manage ' + name, onClick: () => manage(row) },
                    React.createElement("svg", { width: "20", height: "20", viewBox: "0 0 20 20", fill: "currentColor", "aria-hidden": "true" }, [4, 10, 16].map(x => React.createElement("circle", { key: x, cx: x, cy: "10", r: "1.55" })))))));
}
export function Uploads({ manager, items = [], request, onChanged }) {
    const [query, setQuery] = React.useState('');
    const [filter, setFilter] = React.useState('All');
    const [page, setPage] = React.useState(0);
    const [selected, select] = React.useState(null);
    const rows = React.useMemo(() => items.map(item => describe(item, manager)), [items, manager]);
    const matching = rows.filter(row => row.search.includes(query.trim().toLocaleLowerCase()));
    const filtered = filter === 'All' ? matching : matching.filter(row => row.group === filter);
    const last = Math.max(0, Math.ceil(filtered.length / pageSize) - 1);
    const current = Math.min(last, page);
    const start = current * pageSize;
    const visible = filtered.slice(start, start + pageSize);
    const row = selected && rows.find(r => r.item.id === selected.item.id && r.id === selected.id && r.label === selected.label);
    return React.createElement("section", { className: "ds-panel du-panel", "aria-label": "Document history" },
        React.createElement("div", { className: "du-tools" },
            React.createElement("div", { role: "group", "aria-label": "Document status", className: "du-filters" }, filters.map(group => {
                if (group !== 'All' && group !== filter && !rows.some(r => r.group === group))
                    return null;
                const count = group === 'All' ? matching.length : matching.filter(r => r.group === group).length;
                return React.createElement("button", { key: group, type: "button", "aria-pressed": group === filter, onClick: () => { setFilter(group); setPage(0); } },
                    group,
                    React.createElement("span", null, count));
            })),
            React.createElement("select", { "aria-label": "Document status", className: "du-select", value: filter, onChange: e => { setFilter(e.target.value); setPage(0); } }, filters.filter(group => group === 'All' || group === filter || rows.some(r => r.group === group)).map(group => React.createElement("option", { key: group, value: group },
                group === 'All' ? 'All documents' : group,
                " (",
                group === 'All' ? matching.length : matching.filter(r => r.group === group).length,
                ")"))),
            React.createElement("label", { className: "du-search" },
                React.createElement(Icon, { name: "search", size: 17 }),
                React.createElement("input", { type: "search", "aria-label": "Search documents", placeholder: "Search documents", value: query, onChange: e => { setQuery(e.target.value); setPage(0); } }))),
        visible.length ? React.createElement("div", { className: "ds-scroll" },
            React.createElement("table", { className: "ds-table du-table", "aria-label": "Documents" },
                React.createElement("thead", null,
                    React.createElement("tr", null, ['Document', 'Uploaded', 'Status', 'Actions'].map(t => React.createElement("th", { scope: "col", key: t }, t)))),
                React.createElement("tbody", null, visible.map(r => React.createElement(DocumentRow, { key: r.item.id, row: r, manage: select }))))) : React.createElement("div", { className: "du-empty", role: "status" },
            React.createElement("span", { className: "du-paper" },
                React.createElement(FileIcon, null)),
            React.createElement("strong", null, rows.length ? 'No matching documents' : 'No documents yet'),
            rows.length ? React.createElement("button", { className: "ds-button", type: "button", onClick: () => { setQuery(''); setFilter('All'); setPage(0); } }, "Clear filters")
                : React.createElement("p", { className: "ds-muted" }, manager ? 'No uploads in this period.' : 'Your uploaded PDFs will appear here.')),
        last > 0 && React.createElement("div", { className: "ds-row du-pages" },
            React.createElement("span", { role: "status" },
                start + 1,
                "\u2013",
                start + visible.length,
                " of ",
                filtered.length),
            React.createElement("div", { className: "ds-actions" },
                React.createElement("button", { type: "button", className: "ds-button", disabled: !current, "aria-label": "Previous page", onClick: () => setPage(current - 1) },
                    React.createElement(Icon, { name: "left", size: 16 })),
                React.createElement("button", { type: "button", className: "ds-button", disabled: current === last, "aria-label": "Next page", onClick: () => setPage(current + 1) },
                    React.createElement(Icon, { name: "right", size: 16 })))),
        row && React.createElement(Manage, { row: row, request: request, onChanged: onChanged, close: () => select(null) }));
}
