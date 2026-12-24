import { r as React, L as Link } from './index-EerCaxE5-341e1018fc.js';
import { Picture } from './gallery-341e1018fc.js';
import { Dialog, Glyph, Notice, useListing, dateLabel, count, folderLink } from './desk-341e1018fc.js';
import { documentPath } from './museum-api-341e1018fc.js';
const documentsApi = '/api/curator/documents';
const statusLabel = { pending: 'Pending approval', approved: 'Approved', rejected: 'Rejected' };
const indexLabel = { queued: 'Queued', processing: 'Processing', indexed: 'Indexed', failed: 'Indexing failed' };
const pipelineLabel = { searchable: 'Searchable', graph_ready: 'Graph ready' };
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
const actions = {
    retry: ['Retry indexing?', 'The guide will rebuild the index from the source document.', 'Retry now'],
    cancel: ['Cancel indexing?', 'This document will be hidden from search until indexing resumes.', 'Stop indexing'],
    approve: ['Approve document?', 'The PDF will be queued for indexing. Once indexed, it can be used in answers for this folder.', 'Confirm approval'],
    reject: ['Reject document?', 'The PDF will be removed. The uploader will see your reason.', 'Confirm rejection'],
    delete: ['Delete document?', 'This permanently removes the PDF and its indexed text.', 'Confirm deletion']
};
function Decision({ row, action, request, close, done }) {
    const [reason, explain] = React.useState('');
    const [busy, setBusy] = React.useState(false);
    const [error, fail] = React.useState('');
    const [title, message, submit] = action === 'delete' && row.origin === 'watch'
        ? ['Delete document?', 'The original file stays in the watched folder. Remove it there to prevent reimport.', 'Confirm deletion']
        : actions[action];
    const reject = action === 'reject';
    async function confirm(event) {
        event.preventDefault();
        if (busy || reject && !reason.trim())
            return;
        setBusy(true);
        fail('');
        try {
            const path = documentPath(row.folder_id, row.doc_id);
            if (action === 'delete')
                await request(path, { method: 'DELETE' });
            else
                await request(path + '/' + action, { method: 'POST', body: reject ? { reason: reason.trim() } : {} });
            done();
        }
        catch (e) {
            fail(e.message);
        }
        finally {
            setBusy(false);
        }
    }
    return React.createElement(Dialog, { title: title, busy: busy, close: close },
        React.createElement("form", { className: "ds-stack dc-form", onSubmit: confirm },
            React.createElement("p", null,
                React.createElement("strong", null, row.original_filename),
                React.createElement("br", null),
                row.stored_filename),
            React.createElement("p", null, message),
            reject && React.createElement("label", null,
                "Rejection reason",
                React.createElement("textarea", { rows: "4", required: true, maxLength: 1000, value: reason, onChange: e => explain(e.target.value), disabled: busy })),
            error && React.createElement("p", { role: "alert", className: "ds-error" }, error),
            React.createElement("div", { className: "ds-actions dm-footer" },
                React.createElement("button", { type: "button", className: "ds-button", disabled: busy, onClick: close }, "Cancel"),
                React.createElement("button", { className: 'ds-button ds-primary' + (action === 'approve' ? '' : ' dc-reject'), disabled: busy || reject && !reason.trim() }, busy ? 'Saving…' : submit))));
}
function ScanReport({ row, base, request }) {
    const [pages, show] = React.useState(null);
    const [error, fail] = React.useState('');
    async function load(event) {
        if (!event.currentTarget.open)
            return;
        fail('');
        try {
            show((await request(base + '/status')).ocr_pages || []);
        }
        catch (e) {
            fail(e.message);
        }
    }
    if (!row.ocr_count)
        return null;
    return React.createElement("details", { className: "dc-report", onToggle: load },
        React.createElement("summary", { className: row.retake_count ? 'dc-bad' : '' },
            "OCR read ",
            count(row.ocr_count),
            " ",
            row.ocr_count === 1 ? 'page' : 'pages',
            row.retake_count > 0 && ' · Retake ' + count(row.retake_count)),
        error ? React.createElement("p", { role: "alert" }, error) : !pages ? React.createElement("small", null, "Loading\u2026") :
            React.createElement("div", { tabIndex: 0, "aria-label": "OCR results" }, pages.map(p => React.createElement("small", { key: p.page, className: p.retake ? 'dc-bad' : '' },
                "Page ",
                p.page,
                " \u00B7 ",
                p.engine,
                p.confidence != null && ' · ' + Math.round(p.confidence) + '% confidence',
                p.blur && ' · Blurred',
                p.split && ' · Spread',
                p.retake && ' · Photograph again'))));
}
function DocumentRow({ row, manager, folderId, choose, request }) {
    const base = documentPath(row.folder_id, row.doc_id);
    const pending = row.status === 'pending';
    const rejected = row.status === 'rejected';
    const failed = row.index_status === 'failed';
    const active = row.status === 'approved' && ['queued', 'processing'].includes(row.index_status);
    return React.createElement("article", { className: "dc-doc" },
        React.createElement(Picture, { src: row.image_url, loading: "lazy" }),
        React.createElement("div", null,
            React.createElement("h3", null, row.original_filename),
            row.replaces_doc_id && React.createElement("p", null,
                pending ? 'Approval will replace' : 'Replaces',
                " document ",
                row.replaces_doc_id),
            React.createElement("small", null,
                row.stored_filename,
                row.page_count > 0 ? ' · ' + count(row.page_count) + ' pages' : ''),
            !folderId && React.createElement(Link, { className: "ds-inline", to: folderLink(manager, row.folder_id) },
                row.folder_name,
                " ",
                React.createElement(Glyph, { name: "next", size: 14 })),
            React.createElement("p", null,
                "Uploaded by ",
                row.uploaded_by,
                " \u00B7 ",
                dateLabel(row.created_at)),
            row.approved_by && React.createElement("p", null,
                "Approved by ",
                row.approved_by,
                " \u00B7 ",
                dateLabel(row.approved_at || row.updated_at)),
            row.rejection_reason && React.createElement("p", { className: "dc-bad" }, row.rejection_reason),
            row.error && React.createElement("p", { className: "dc-bad" }, row.error),
            React.createElement(ScanReport, { row, base, request })),
        React.createElement("div", { className: "dc-status" },
            React.createElement("span", { className: "ds-tag", "data-tone": pending ? 'warn' : rejected ? 'bad' : 'good' }, statusLabel[row.status] || row.status),
            row.status === 'approved' && React.createElement("small", { className: failed ? 'dc-bad' : '' }, indexLabel[row.index_status]),
            pipelineLabel[row.pipeline_status] && React.createElement("small", null, pipelineLabel[row.pipeline_status]),
            active && row.progress?.current > 0 && React.createElement("small", null,
                "Page ",
                row.progress.current,
                row.progress.total > 0 && ' of ' + row.progress.total,
                row.chunk_count > 0 && ' · Searchable'),
            row.retry_at > 0 && failed && React.createElement("small", null,
                "Retry at ",
                new Date(row.retry_at * 1000).toLocaleTimeString()),
            row.graph_status === 'failed' && React.createElement("small", { className: "dc-bad" }, row.graph_error || 'Graph failed')),
        React.createElement("div", { className: "ds-actions" },
            !rejected && row.has_pdf !== false && React.createElement("a", { className: "ds-button", href: base + '/pdf', target: "_blank", rel: "noopener noreferrer" },
                /\.pdf$/i.test(row.original_filename || '') ? 'View PDF' : 'View file',
                " ",
                React.createElement(Glyph, { name: "diag", size: 15 })),
            manager && active && React.createElement("button", { className: "ds-button", disabled: Boolean(row.cancel_requested), onClick: () => choose(row, 'cancel') }, row.cancel_requested ? 'Stopping…' : 'Cancel indexing'),
            manager && failed && React.createElement("button", { className: "ds-button", onClick: () => choose(row, 'retry') }, "Retry indexing"),
            rejected && React.createElement(Link, { className: "ds-button", to: '/add-document?folder=' + encodeURIComponent(row.folder_id) }, "Resubmit"),
            manager && pending && React.createElement(React.Fragment, null,
                React.createElement("button", { className: "ds-button ds-primary", onClick: () => choose(row, 'approve') }, "Approve"),
                React.createElement("button", { className: "ds-button dc-bad", onClick: () => choose(row, 'reject') }, "Reject")),
            manager && React.createElement("button", { className: "ds-button dc-bad", onClick: () => choose(row, 'delete') }, "Delete")));
}
export function DocumentList({ items = [], manager, folderId, request, reload, notifications }) {
    const [query, search] = React.useState('');
    const [group, filter] = React.useState(!folderId && manager ? 'pending' : 'all');
    const [decision, set] = React.useState(null);
    const [notice, tell] = React.useState('');
    const [page, go] = React.useState(0);
    const text = query.trim().toLowerCase();
    const list = items.filter(row => (!folderId || row.folder_id === folderId) && (group === 'all' || row.status === group || row.index_status === group || row.pipeline_status === group ||
        (group === 'searchable' && (row.index_status === 'indexed' || (row.index_status === 'processing' && row.chunk_count > 0 && !row.cancel_requested)))) &&
        [row.original_filename, row.stored_filename, row.doc_id, row.folder_name, row.uploaded_by, row.approved_by].join(' ').toLowerCase().includes(text));
    const pageSize = 12;
    const last = Math.max(0, Math.ceil(list.length / pageSize) - 1);
    const current = Math.min(page, last);
    const target = decision && items.find(row => row.doc_id === decision.id && row.status === decision.status);
    function choose(row, action) { set({ id: row.doc_id, status: row.status, action }); }
    function done() {
        tell({ approve: 'Document approved and queued for indexing.', reject: 'Document rejected.', delete: 'Document deleted.', retry: 'Indexing queued.', cancel: 'Cancellation requested.' }[decision.action]);
        set(null);
        reload();
    }
    function show(id) {
        filter('all');
        go(0);
        search(items.find(row => row.id === id)?.doc_id || '');
    }
    return React.createElement(React.Fragment, null,
        notifications && React.createElement(Alerts, { data: notifications, request: request, open: show, reload: reload }),
        React.createElement("section", { className: "ds-panel dc-requests" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null,
                    manager && group === 'pending' ? 'Approval queue' : 'Documents',
                    " ",
                    React.createElement("span", { className: "ds-total" }, count(list.length))),
                React.createElement("div", { className: "ds-actions" },
                    React.createElement("label", { className: "du-search" },
                        React.createElement(Glyph, { name: "search", size: 17 }),
                        React.createElement("input", { type: "search", "aria-label": "Search documents", placeholder: "Search documents", value: query, onChange: e => { search(e.target.value); go(0); } })),
                    React.createElement("select", { "aria-label": "Document status", value: group, onChange: e => { filter(e.target.value); go(0); } }, Object.entries({ all: 'All statuses', ...statusLabel, ...indexLabel, ...pipelineLabel }).map(([key, label]) => React.createElement("option", { key: key, value: key }, label))))),
            notice && React.createElement("p", { role: "status", className: "dm-note" }, notice),
            !list.length && React.createElement("p", { className: "ds-blank ds-muted" }, !items.length ? 'No documents yet.' : group === 'pending' && !text ? 'No documents awaiting approval.' : 'No matching documents.'),
            list.slice(current * pageSize, (current + 1) * pageSize).map(row => React.createElement(DocumentRow, { key: row.doc_id, row, manager, folderId, choose, request })),
            last > 0 && React.createElement("div", { className: "ds-row du-pages" },
                React.createElement("span", { role: "status" },
                    "Page ",
                    current + 1,
                    " of ",
                    last + 1),
                React.createElement("div", { className: "ds-actions" },
                    React.createElement("button", { className: "ds-button", disabled: !current, onClick: () => go(current - 1) }, "Previous"),
                    React.createElement("button", { className: "ds-button", disabled: current === last, onClick: () => go(current + 1) }, "Next")))),
        target && React.createElement(Decision, { row: target, action: decision.action, request: request, close: () => set(null), done: done }));
}
export function Documents({ manager, request, revision, overview = false, reload }) {
    const listing = useListing(request, documentsApi, revision, overview ? 30000 : 6000);
    const { data } = listing;
    const summary = data?.summary;
    if (!data)
        return React.createElement(Notice, { state: listing });
    return React.createElement(React.Fragment, null,
        React.createElement(Notice, { state: listing }),
        overview ? summary && React.createElement("section", { className: "ds-panel dc-summary" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null,
                    "Collection documents ",
                    React.createElement("span", { className: "ds-total" }, "All dates")),
                React.createElement(Link, { to: "/manager?section=documents&requests=all", className: "ds-inline" },
                    "Approval queue (",
                    count(summary.pending),
                    ") ",
                    React.createElement(Glyph, { name: "right" }))),
            React.createElement("dl", { className: "dc-totals", "aria-label": "Document summary" }, Object.entries({ pending: 'Pending approval', processing: 'Processing', ready: 'Indexed', failed: 'Failed jobs' })
                .map(([key, label]) => React.createElement("div", { key: key },
                React.createElement("dt", null, label),
                React.createElement("dd", { className: key === 'failed' && summary[key] ? 'dc-bad' : '' }, count(summary[key])))))) : React.createElement(DocumentList, { items: data.items, manager: manager, notifications: data, request: request, reload: reload }));
}
