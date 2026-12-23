import { r as React, L as Link } from './index-EerCaxE5-76ac676833.js';
import { QRActions } from './gallery-76ac676833.js';
import { Glyph, Notice, useListing, dateLabel, count } from './desk-76ac676833.js';
export const documentsApi = '/api/curator/documents';
const apiFor = id => documentsApi + '/' + encodeURIComponent(id);
const titleFor = row => row.kind === 'update' ? 'Existing artifact update' : 'New artifact';
const statusFor = row => ({ pending: 'Pending approval', approved: 'Approved', rejected: 'Rejected' })[row.approval];
const isLive = row => row.approval === 'approved' && row.ingestion === 'ready' && row.version_status === 'active';
const openFailure = row => row.approval === 'approved' && row.ingestion === 'failed';
const versionFor = row => row.version ? 'v' + row.version : row.approval === 'rejected' ? 'No version' : 'Awaiting approval';
const labelFor = value => (value || '').replaceAll('_', ' ').replace(/^./, letter => letter.toUpperCase());
const when = row => Date.parse(row.decided_at || row.created_at);
export const fileSize = n => n >= 1048576 ? (n / 1048576).toFixed(2) + ' MB' : Math.ceil(n / 1024) + ' KB';
const totals = [
    ['active', 'Active artifacts'], ['pending', 'Pending approval'], ['updates', 'Pending updates'],
    ['approved', 'Approved documents'], ['rejected', 'Rejected documents'], ['processing', 'Processing'],
    ['ready', 'Ready for questions'], ['failed', 'Failed jobs']
];
function Status({ row }) {
    const failed = row.ingestion === 'failed';
    const processing = ['queued', 'processing'].includes(row.ingestion);
    return React.createElement("div", { className: "dc-status" },
        React.createElement("span", { className: "ds-tag", "data-tone": row.approval === 'rejected' ? 'bad' : row.approval === 'pending' ? 'warn' : 'good' }, statusFor(row)),
        row.approval === 'approved' && React.createElement("small", { className: failed ? 'dc-bad' : '' }, isLive(row) ? 'Ready for questions' : failed ? 'Processing failed' : processing ? labelFor(row.stage || row.ingestion) : labelFor(row.version_status)));
}
function Alerts({ data, request, reload, open }) {
    const [saving, setSaving] = React.useState(null);
    const [error, fail] = React.useState('');
    const [onlyUnread, toggle] = React.useState(false);
    const list = (data.notifications || []).filter(n => !onlyUnread || !n.read_at);
    async function read(id) {
        if (saving !== null)
            return;
        setSaving(id);
        fail('');
        try {
            await request(documentsApi + '/notifications/' + encodeURIComponent(id) + '/read', { method: 'POST', body: {} });
            reload();
        }
        catch (e) {
            fail(e.message);
        }
        finally {
            setSaving(null);
        }
    }
    return React.createElement("details", { className: "ds-panel ds-fold dc-alerts" },
        React.createElement("summary", null,
            "Notifications ",
            React.createElement("span", { className: "ds-tag", "data-tone": data.unread ? 'warn' : '' },
                count(data.unread),
                " unread"),
            React.createElement(Glyph, { name: "down" })),
        React.createElement("div", null,
            error && React.createElement("p", { role: "alert", className: "ds-error" }, error),
            React.createElement("div", { className: "ds-row" },
                React.createElement("label", null,
                    React.createElement("input", { type: "checkbox", checked: onlyUnread, onChange: () => toggle(!onlyUnread) }),
                    "Unread only"),
                React.createElement("button", { className: "ds-inline", disabled: !data.unread || saving !== null, onClick: () => read(0) }, "Mark all as read")),
            React.createElement("div", { className: "ds-scroll", tabIndex: 0, role: "region", "aria-label": "Document notifications" },
                !list.length && React.createElement("p", { className: "ds-muted ds-blank" }, onlyUnread ? 'No unread notifications.' : 'No notifications yet.'),
                list.map(n => React.createElement("article", { className: "ds-row dc-alert", key: n.id, "data-new": !n.read_at },
                    React.createElement("div", null,
                        React.createElement("p", null, n.message),
                        React.createElement("small", null,
                            dateLabel(n.created_at),
                            " \u00B7 Request #",
                            n.request_id)),
                    React.createElement("div", { className: "ds-actions" },
                        data.items.some(row => row.id === n.request_id) && React.createElement("button", { type: "button", className: "ds-inline", onClick: () => open(n.request_id) }, "View request"),
                        !n.read_at && React.createElement("button", { type: "button", className: "ds-button", disabled: saving !== null, onClick: () => read(n.id) }, "Mark as read")))))));
}
function Summary({ summary }) {
    return React.createElement("dl", { className: "dc-totals", "aria-label": "Document summary" }, totals.map(([key, label]) => React.createElement("div", { key: key },
        React.createElement("dt", null, label),
        React.createElement("dd", { className: key === 'failed' && summary[key] ? 'dc-bad' : '' }, count(summary[key])))));
}
function RecentDocuments({ items, kind, open }) {
    const list = items.filter(row => row.kind === kind && row.approval === 'approved').sort((a, b) => when(b) - when(a)).slice(0, 5);
    return React.createElement("section", { className: "ds-panel dc-recent" },
        React.createElement("h2", null, kind === 'new' ? 'Recently added artifacts' : 'Recently updated artifacts'),
        !list.length && React.createElement("p", { className: "ds-muted" },
            "No approved ",
            kind === 'new' ? 'additions' : 'updates',
            " yet."),
        list.map(row => React.createElement("article", { key: row.id },
            React.createElement("div", { className: "ds-row" },
                React.createElement("button", { className: "ds-inline", "aria-haspopup": "dialog", onClick: () => open(row.id) }, row.artifact_name),
                React.createElement(Status, { row: row })),
            React.createElement("p", null,
                row.artifact_id,
                " \u00B7 ",
                row.filename,
                " \u00B7 ",
                row.previous_version ? 'v' + row.previous_version + ' → ' : '',
                versionFor(row)),
            React.createElement("p", null,
                kind === 'new' ? 'Submitted' : 'Updated',
                " by ",
                row.submitted_by,
                " \u00B7 Approved by ",
                row.decided_by,
                " \u00B7 ",
                dateLabel(row.decided_at)))));
}
const groups = [
    ['all', 'All requests', () => true],
    ['pending', 'Pending approval', r => r.approval === 'pending'],
    ['approved', 'Approved', r => r.approval === 'approved'],
    ['processing', 'Processing', r => ['queued', 'processing'].includes(r.ingestion)],
    ['ready', 'Ready for questions', isLive],
    ['failed', 'Failed', openFailure],
    ['rejected', 'Rejected', r => r.approval === 'rejected']
];
const pageSize = 8;
function RequestList({ items, manager, open, group, setGroup }) {
    const [query, search] = React.useState('');
    const [kind, filter] = React.useState('all');
    const [sort, order] = React.useState('latest');
    const [page, go] = React.useState(0);
    const text = query.trim().normalize('NFC').toLowerCase();
    const matches = groups.find(([key]) => key === group)[2];
    const list = items.filter(row => matches(row) && (kind === 'all' || kind === row.kind) &&
        [row.id, row.artifact_id, row.artifact_name, row.filename, row.folder, row.submitted_by, row.decided_by].join(' ').normalize('NFC').toLowerCase().includes(text));
    list.sort((a, b) => sort === 'name' ? a.artifact_name.localeCompare(b.artifact_name) :
        (sort === 'oldest' ? 1 : -1) * (Date.parse(a.created_at) - Date.parse(b.created_at)));
    const last = Math.max(0, Math.ceil(list.length / pageSize) - 1);
    const current = Math.min(last, page);
    const start = current * pageSize;
    return React.createElement("section", { className: "ds-panel du-panel dc-requests" },
        React.createElement("div", { className: "du-tools" },
            React.createElement("h2", null,
                manager && group === 'pending' ? 'Artifact approval queue' : 'Document requests',
                " ",
                React.createElement("span", { className: "ds-total" }, count(list.length))),
            React.createElement("label", { className: "du-search" },
                React.createElement(Glyph, { name: "search", size: 16 }),
                React.createElement("input", { type: "search", value: query, "aria-label": "Search requests", placeholder: "Search requests", onChange: e => { search(e.target.value); go(0); } }))),
        React.createElement("div", { className: "ds-actions dc-filters" },
            React.createElement("select", { "aria-label": "Request status", value: group, onChange: e => { setGroup(e.target.value); go(0); } }, groups.map(([key, label, fn]) => React.createElement("option", { key: key, value: key },
                label,
                " (",
                items.filter(fn).length,
                ")"))),
            React.createElement("select", { "aria-label": "Request type", value: kind, onChange: e => { filter(e.target.value); go(0); } },
                React.createElement("option", { value: "all" }, "All types"),
                React.createElement("option", { value: "new" }, "New artifacts"),
                React.createElement("option", { value: "update" }, "Updates")),
            React.createElement("select", { "aria-label": "Sort requests", value: sort, onChange: e => { order(e.target.value); go(0); } },
                React.createElement("option", { value: "latest" }, "Newest first"),
                React.createElement("option", { value: "oldest" }, "Oldest first"),
                React.createElement("option", { value: "name" }, "Artifact name"))),
        !list.length ? React.createElement("div", { className: "du-empty ds-muted", role: "status" },
            !items.length ? 'No requests yet.' : !query && group === 'pending' && kind === 'all' ? 'The approval queue is empty.' : 'No matching requests.',
            items.length > 0 && React.createElement("button", { className: "ds-inline", onClick: () => { setGroup('all'); search(''); filter('all'); go(0); } }, "View all requests")) : React.createElement("div", { className: "ds-scroll" },
            React.createElement("table", { className: "ds-table du-table", "aria-label": "Artifact document requests" },
                React.createElement("thead", null,
                    React.createElement("tr", null, ['Artifact and PDF', 'Submission', 'Status', 'Actions'].map(t => React.createElement("th", { key: t, scope: "col" }, t)))),
                React.createElement("tbody", null, list.slice(start, start + pageSize).map(row => React.createElement("tr", { key: row.id },
                    React.createElement("td", null,
                        React.createElement("strong", null, row.artifact_name),
                        React.createElement("small", null,
                            "#",
                            row.id,
                            " \u00B7 ",
                            titleFor(row),
                            row.artifact_id && ' · ' + row.artifact_id),
                        React.createElement("small", null,
                            row.folder,
                            " / ",
                            row.filename,
                            " \u00B7 ",
                            fileSize(row.size)),
                        row.reason && React.createElement("small", null,
                            "Update reason \u00B7 ",
                            row.reason)),
                    React.createElement("td", { className: "dc-author" },
                        row.submitted_by,
                        " \u00B7 ",
                        labelFor(row.submitter_role.toLowerCase()),
                        React.createElement("small", null, dateLabel(row.created_at))),
                    React.createElement("td", null,
                        React.createElement(Status, { row: row }),
                        row.rejection_reason && React.createElement("small", null, row.rejection_reason),
                        row.error && React.createElement("small", null, row.error)),
                    React.createElement("td", null,
                        React.createElement("div", { className: "du-links" },
                            isLive(row) && React.createElement(Link, { to: '/artifact/' + encodeURIComponent(row.artifact_id) }, "Open guide"),
                            row.approval !== 'rejected' && React.createElement("a", { href: apiFor(row.id) + '/pdf', target: "_blank", rel: "noopener noreferrer" }, "View PDF"),
                            React.createElement("button", { className: 'ds-button' + (manager && row.approval === 'pending' ? ' ds-primary' : ''), "aria-haspopup": "dialog", onClick: () => open(row.id) }, manager && row.approval === 'pending' ? 'Review' : manager && openFailure(row) ? 'Review failure' : 'Details')))))))),
        last > 0 && React.createElement("div", { className: "ds-row du-pages" },
            React.createElement("span", { role: "status" },
                start + 1,
                "\u2013",
                Math.min(start + pageSize, list.length),
                " of ",
                list.length),
            React.createElement("div", { className: "ds-actions" },
                React.createElement("button", { className: "ds-button", disabled: current === 0, onClick: () => go(current - 1) }, "Previous"),
                React.createElement("button", { className: "ds-button", disabled: current === last, onClick: () => go(current + 1) }, "Next"))));
}
const actions = {
    approve: ['Approve', 'Approval starts automatic processing. Visitors can ask questions once the new version is ready.'],
    reject: ['Reject', 'The submitter will receive your reason. The current collection will stay as it is.'],
    retry: ['Retry ingestion', 'The guide will process the approved PDF again.']
};
function Review({ row, manager, request, items, open, close, changed }) {
    const [action, choose] = React.useState('');
    const [compare, toggle] = React.useState(false);
    const [reason, explain] = React.useState('');
    const [error, fail] = React.useState('');
    const [busy, save] = React.useState(false);
    const dialog = React.useRef();
    const locked = React.useRef(false);
    const heading = React.useId();
    const pending = row.approval === 'pending';
    const failed = openFailure(row);
    const allowed = { approve: pending, reject: pending || failed, retry: failed };
    const update = row.kind === 'update';
    const base = apiFor(row.id);
    const history = row.artifact_id ? items.filter(other => other.artifact_id === row.artifact_id).sort((a, b) => when(b) - when(a)) : [row];
    const fields = [
        ['Request', titleFor(row) + ' · #' + row.id], ['Artifact ID', row.artifact_id || 'Assigned on approval'],
        ['Folder', row.folder], ['PDF', row.filename + ' · ' + fileSize(row.size)],
        ['Submitted by', row.submitted_by + ' · ' + row.submitter_role], ['Submitted', dateLabel(row.created_at)],
        ['Document version', versionFor(row) + ' · ' + labelFor(row.version_status)], ['Ingestion', labelFor(row.stage || row.ingestion)],
        ...(row.previous_version ? [['Previous version', 'v' + row.previous_version]] : []),
        ...(row.decided_at ? [[statusFor(row) + ' by', row.decided_by], ['Decision', dateLabel(row.decided_at)]] : [])
    ];
    React.useEffect(() => {
        const node = dialog.current;
        node.showModal();
        return () => node.close();
    }, []);
    React.useEffect(() => {
        if (!action)
            return;
        dialog.current.scrollTop = 0;
        dialog.current.querySelector('textarea,button')?.focus();
    }, [action]);
    async function confirm(event) {
        event.preventDefault();
        if (!manager || locked.current || !allowed[action] || action === 'reject' && !reason.trim())
            return;
        locked.current = true;
        save(true);
        fail('');
        try {
            await request(base + '/' + action, { method: 'POST', body: action === 'reject' ? { reason: reason.trim() } : {} });
            changed(action);
        }
        catch (e) {
            fail(e.message);
        }
        finally {
            locked.current = false;
            save(false);
        }
    }
    return React.createElement("dialog", { ref: dialog, className: 'dm-dialog dc-dialog' + (compare && !action ? ' dc-compare' : ''), "aria-labelledby": heading, onCancel: e => { e.preventDefault(); if (!busy)
            close(); } }, action ? React.createElement("form", { className: "ds-stack", onSubmit: confirm, "aria-busy": busy },
        React.createElement("h2", { id: heading },
            actions[action][0],
            action === 'retry' ? '' : (failed ? ' failed request #' : ' request #') + row.id,
            "?"),
        React.createElement("p", null,
            React.createElement("strong", null, row.artifact_name),
            React.createElement("br", null),
            row.filename),
        React.createElement("p", null, action === 'reject' && failed ?
            'This closes the failed request and ends retries. The submitter will receive your reason and can resubmit a corrected PDF. The current collection stays unchanged.' :
            actions[action][1]),
        action === 'reject' && React.createElement("label", null,
            "Rejection reason",
            React.createElement("textarea", { rows: "4", maxLength: 1000, value: reason, onChange: e => explain(e.target.value), disabled: busy, required: true })),
        error && React.createElement("p", { role: "alert", className: "ds-error" }, error),
        React.createElement("div", { className: "ds-actions dm-footer" },
            React.createElement("button", { className: "ds-button", type: "button", disabled: busy, onClick: () => { choose(''); fail(''); } }, "Cancel"),
            React.createElement("button", { className: 'ds-button ds-primary' + (action === 'reject' ? ' dc-reject' : ''), type: "submit", disabled: busy || action === 'reject' && !reason.trim() }, busy ? 'Saving…' : 'Confirm ' + ({ approve: 'approval', reject: 'rejection', retry: 'retry' })[action]))) : React.createElement("div", { className: "ds-stack" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("h2", { id: heading }, row.artifact_name),
            React.createElement(Status, { row: row })),
        React.createElement("dl", { className: "ds-facts dc-meta" }, fields.map(([label, value]) => React.createElement("div", { key: label },
            React.createElement("dt", null, label),
            React.createElement("dd", null, value)))),
        row.reason && React.createElement("p", { className: "dm-note" },
            React.createElement("b", null, "Update reason"),
            row.reason),
        row.rejection_reason && React.createElement("p", { className: "ds-error" },
            "Rejection reason \u00B7 ",
            row.rejection_reason),
        row.error && React.createElement("p", { className: "ds-error" }, row.error),
        React.createElement("div", { className: "ds-actions" },
            row.approval !== 'rejected' && React.createElement("a", { href: base + '/pdf', target: "_blank", rel: "noopener noreferrer", className: "ds-button" },
                "View document ",
                React.createElement(Glyph, { name: "diag", size: 16 })),
            manager && update && pending && React.createElement("button", { type: "button", className: "ds-button", "aria-expanded": compare, onClick: () => toggle(!compare) }, compare ? 'Close comparison' : 'Compare PDFs'),
            manager && update && row.ingestion === 'ready' && row.previous_version > 0 && React.createElement("a", { className: "ds-inline", href: base + '/previous', target: "_blank", rel: "noopener noreferrer" },
                "Previous PDF (v",
                row.previous_version,
                ") ",
                React.createElement(Glyph, { name: "diag", size: 16 })),
            isLive(row) && React.createElement(QRActions, { id: row.artifact_id }),
            (update || isLive(row)) && React.createElement(Link, { className: "ds-inline", to: '/artifact/' + encodeURIComponent(row.artifact_id) }, "View artifact details"),
            (isLive(row) || row.approval === 'rejected') && React.createElement(Link, { to: '/add-document' + (update || isLive(row) ? '?artifact=' + encodeURIComponent(row.artifact_id) : ''), className: "ds-inline" }, isLive(row) ? 'Update document' : 'Resubmit')),
        compare && React.createElement("div", { className: "dc-pair" }, [['current', 'Current PDF'], ['pdf', 'Proposed PDF']].map(([url, label]) => React.createElement("div", { key: url },
            React.createElement("a", { href: base + '/' + url, className: "ds-inline", target: "_blank", rel: "noopener noreferrer" },
                label,
                " ",
                React.createElement(Glyph, { name: "diag", size: 16 })),
            React.createElement("iframe", { title: label, src: base + '/' + url })))),
        React.createElement("details", { className: "ds-panel ds-fold" },
            React.createElement("summary", null,
                "Version history ",
                React.createElement(Glyph, { name: "down" })),
            React.createElement("div", null, history.map(item => React.createElement("div", { className: "ds-row dc-history", key: item.id },
                React.createElement("div", null,
                    React.createElement("b", null,
                        item.version ? 'v' + item.version + ' · ' : '',
                        item.filename),
                    React.createElement("small", null,
                        "#",
                        item.id,
                        " \u00B7 ",
                        dateLabel(item.decided_at || item.created_at),
                        " \u00B7 ",
                        labelFor(item.version_status))),
                item.id !== row.id ? React.createElement("button", { className: "ds-inline", type: "button", onClick: () => open(item.id) }, "View details") : React.createElement(Status, { row: item }))))),
        React.createElement("div", { className: "ds-actions dm-footer" },
            React.createElement("button", { className: "ds-button", type: "button", onClick: close }, "Close"),
            manager && allowed.reject && React.createElement("button", { className: "ds-button dc-bad", type: "button", onClick: () => choose('reject') }, failed ? 'Reject after failure' : 'Reject'),
            manager && allowed.approve && React.createElement("button", { className: "ds-button ds-primary", type: "button", onClick: () => choose('approve') }, "Approve"),
            manager && allowed.retry && React.createElement("button", { className: "ds-button ds-primary", type: "button", onClick: () => choose('retry') }, "Retry ingestion"))));
}
export function Documents({ manager, request, revision, overview = false, reload }) {
    const [rev, refresh] = React.useReducer(x => x + 1, 0);
    const [group, setGroup] = React.useState(manager ? 'pending' : 'all');
    const [selected, open] = React.useState(null);
    const [message, tell] = React.useState('');
    const listing = useListing(request, documentsApi, [revision, rev].join('/'), 6000);
    const { data } = listing;
    const items = data?.items || [];
    const row = items.find(item => item.id === selected);
    function changed(action) {
        open(null);
        tell(({ approve: 'Approved. The guide will show this version once processing finishes.', reject: 'Request rejected. The submitter has been notified.', retry: 'Processing queued again.' })[action]);
        setGroup(action === 'reject' ? 'rejected' : 'approved');
        refresh();
        reload();
    }
    if (!data)
        return React.createElement(Notice, { state: listing });
    if (!data.summary)
        return null;
    return React.createElement(React.Fragment, null,
        React.createElement(Notice, { state: listing }),
        React.createElement(Alerts, { data: data, request: request, open: open, reload: refresh }),
        manager && React.createElement("section", { className: "ds-panel dc-summary" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null,
                    "Collection documents ",
                    React.createElement("span", { className: "ds-total" }, "All dates")),
                overview ? React.createElement(Link, { to: "/manager?section=documents", className: "ds-inline" },
                    "Approval queue (",
                    count(data.summary.pending),
                    ") ",
                    React.createElement(Glyph, { name: "right" })) :
                    React.createElement("button", { className: "ds-inline", onClick: () => setGroup('pending') },
                        "Approval queue (",
                        count(data.summary.pending),
                        ")")),
            React.createElement(Summary, { summary: data.summary })),
        message && React.createElement("p", { className: "dm-note", role: "status" }, message),
        !overview && React.createElement(RequestList, { items, manager, open, group, setGroup }),
        manager && React.createElement("div", { className: "dc-pair" },
            React.createElement(RecentDocuments, { items: items, kind: "new", open: open }),
            React.createElement(RecentDocuments, { items: items, kind: "update", open: open })),
        row && React.createElement(Review, { key: row.id + '-' + row.approval + '-' + row.ingestion, row, manager, request, items, open, changed, close: () => open(null) }));
}
