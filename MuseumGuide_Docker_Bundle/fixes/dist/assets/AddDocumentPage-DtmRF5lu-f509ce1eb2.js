import { r as React, L as Link, c as useLocation } from './index-EerCaxE5-f509ce1eb2.js';
import { StaffOnly, Glyph, Notice, useListing } from './desk-f509ce1eb2.js';
import { documentsApi, fileSize } from './documents-f509ce1eb2.js';
export default function AddDocumentPage() { return React.createElement(StaffOnly, { component: Intake }); }
function Intake({ identity, request }) {
    const manager = identity.role === 'MANAGER';
    const back = manager ? '/manager?section=documents' : '/curator';
    const initial = new URLSearchParams(useLocation().search).get('artifact') || '';
    const [update, setUpdate] = React.useState(!!initial);
    const [revision, reload] = React.useReducer(x => x + 1, 0);
    const catalog = useListing(request, documentsApi + '/catalog', revision);
    const [busy, working] = React.useState(false);
    return React.createElement("div", { className: "desk" },
        React.createElement("div", { className: "ds-curator ds-stack dc-intake" },
            React.createElement(Link, { to: back, className: "ds-back" },
                React.createElement(Glyph, { name: "left", size: 16 }),
                manager ? 'Documents' : 'My uploads'),
            React.createElement("div", { className: "ds-heading" },
                React.createElement("div", null,
                    React.createElement("h1", null, "Add a document"),
                    React.createElement("p", { className: "ds-muted" }, "A manager reviews every PDF before visitors can use it."))),
            React.createElement("section", { className: "ds-stack ds-panel" },
                React.createElement("div", { className: "ds-segment dc-tabs", role: "group", "aria-label": "Document operation" },
                    React.createElement("button", { type: "button", "aria-pressed": !update, disabled: busy, onClick: () => setUpdate(false) }, "Upload New Artifact"),
                    React.createElement("button", { type: "button", "aria-pressed": update, disabled: busy, onClick: () => setUpdate(true) }, "Update Existing Artifact")),
                React.createElement(Notice, { state: catalog }),
                catalog.error && React.createElement("button", { type: "button", className: "ds-button", onClick: reload }, "Retry"),
                catalog.data && React.createElement(Submission, { key: String(update), manager, back, update, request, busy, working, initial, catalog: catalog.data }))));
}
const keyOf = value => value.normalize('NFC').trim().toLowerCase();
function validateFile(file, limit) {
    if (!/\.pdf$/i.test(file.name.trim()) || (file.type && file.type !== 'application/pdf'))
        return 'Choose a PDF file.';
    if (!file.size)
        return 'This file is empty. Choose a readable PDF.';
    if (limit && file.size > limit * 1024 * 1024)
        return 'Choose a PDF no larger than ' + limit + ' MB.';
    return '';
}
function Submission({ manager, back, update, initial, request, catalog, busy, working }) {
    const [target, choose] = React.useState(update ? initial : '');
    const [search, type] = React.useState('');
    const [reason, explain] = React.useState('');
    const [items, set] = React.useState([]);
    const [error, warn] = React.useState('');
    const [dragging, highlight] = React.useState(false);
    const running = React.useRef(false);
    const input = React.useRef();
    const list = catalog.items || [];
    const current = update && list.find(item => item.artifact_id === target);
    const shown = list.filter(item => item === current || keyOf([item.artifact_id, item.artifact_name, item.filename].join(' ')).includes(keyOf(search)));
    const limit = catalog.upload_max_mb;
    const pending = items.filter(item => !item.result);
    const submitted = items.length - pending.length;
    const full = items.length > 0 && !pending.length;
    const folderFor = item => update ? current?.folder : item.folder.trim();
    const conflicts = item => !update && pending.some(other => item !== other &&
        (keyOf(item.file.name) === keyOf(other.file.name) || keyOf(item.folder) === keyOf(other.folder)));
    const ready = pending.length > 0 && (!update || current) && pending.every(item => item.validated && (update || item.name.trim() && item.name.length <= 160) && folderFor(item) && !conflicts(item));
    const reset = () => { set([]); warn(''); explain(''); input.current.value = ''; };
    function pick(files) {
        if (!files.length || running.current)
            return;
        warn('');
        if (files.length > (update ? 1 : 10)) {
            warn(update ? 'Choose one replacement PDF.' : 'Choose up to ten PDFs at a time.');
            return;
        }
        const docs = Array.from(files, file => {
            const stem = file.name.trim().replace(/\.pdf$/i, '');
            return { file, name: stem.replace(/_/g, ' '), folder: stem, problem: validateFile(file, limit) };
        });
        set(docs);
    }
    function patch(file, edits) {
        set(rows => rows.map(item => item.file === file ? { ...item, ...edits } : item));
    }
    function chooseTarget(id) {
        choose(id);
        set(rows => rows.map(item => ({ ...item, validated: false, error: '' })));
    }
    async function submit(event) {
        event.preventDefault();
        if (!ready || running.current)
            return;
        running.current = true;
        working(true);
        warn('');
        try {
            for (const item of pending) {
                const body = new FormData();
                body.set('file', item.file.type ? item.file : new File([item.file], item.file.name, { type: 'application/pdf' }));
                body.set('artifact_name', update ? current.artifact_name : item.name.trim());
                body.set('folder', folderFor(item));
                if (update) {
                    body.set('artifact_id', current.artifact_id);
                    body.set('reason', reason.trim());
                }
                patch(item.file, { saving: true, error: '' });
                try {
                    const result = await request(documentsApi, { method: 'POST', body });
                    patch(item.file, { result, saving: false });
                }
                catch (e) {
                    patch(item.file, { saving: false, error: e.message });
                    if (e.status === 401 || e.status === 403 || e.status === 429)
                        break;
                }
            }
        }
        finally {
            running.current = false;
            working(false);
        }
    }
    return React.createElement("form", { onSubmit: submit, className: "ds-stack dc-form", "aria-busy": busy },
        update && !full && React.createElement("div", { className: "dc-fields" },
            React.createElement("label", null,
                "Find an artifact",
                React.createElement("input", { type: "search", placeholder: "Name, ID or PDF filename", disabled: busy, value: search, onChange: event => type(event.target.value) })),
            React.createElement("label", null,
                "Existing artifact",
                React.createElement("select", { required: true, value: target, disabled: busy, onChange: e => chooseTarget(e.target.value) },
                    React.createElement("option", { value: "" }, shown.length ? 'Select an artifact' : 'No matching artifacts'),
                    shown.map(row => React.createElement("option", { key: row.artifact_id, value: row.artifact_id },
                        row.artifact_name,
                        " \u00B7 ",
                        row.artifact_id)))),
            current && React.createElement("div", { className: "dm-note dc-wide" },
                React.createElement("strong", null,
                    current.artifact_name,
                    " \u00B7 ",
                    current.artifact_id),
                React.createElement("span", null,
                    current.folder,
                    " / ",
                    current.filename,
                    " \u00B7 Version ",
                    current.version),
                React.createElement("p", null, "The current PDF stays available until the new version is ready. The QR code and guide link stay the same."))),
        React.createElement("div", { hidden: full, className: "dc-drop", "data-active": dragging, onDragOver: event => { event.preventDefault(); highlight(true); }, onDragLeave: () => highlight(false), onDrop: event => { event.preventDefault(); highlight(false); pick(event.dataTransfer.files); } },
            React.createElement(Glyph, { name: "upload", size: 25 }),
            React.createElement("label", { className: "ds-button", htmlFor: "document-files" }, update ? 'Select replacement PDF' : 'Select PDF files'),
            React.createElement("input", { type: "file", ref: input, id: "document-files", accept: ".pdf,application/pdf", multiple: !update, disabled: busy, className: "sr-only", "aria-describedby": "document-file-help", onChange: event => { pick(event.target.files); event.target.value = ''; } }),
            React.createElement("p", { className: "ds-muted", id: "document-file-help" },
                update ? 'Drop a revised PDF here' : 'Drop up to 10 PDFs here, one per artifact',
                limit ? ' · ' + limit + ' MB per PDF' : '')),
        error && React.createElement("p", { role: "alert", className: "ds-error" }, error),
        items.map((item, i) => React.createElement(Entry, { key: i, item: item, folder: folderFor(item), current: current, update: update, request: request, disabled: busy, conflict: conflicts(item), patch: edits => patch(item.file, edits), remove: () => set(rows => rows.filter(row => row !== item)) })),
        update && !full && React.createElement("label", null,
            "Reason for update (optional)",
            React.createElement("textarea", { rows: "3", maxLength: 1000, disabled: busy, value: reason, onChange: e => explain(e.target.value) })),
        busy && React.createElement("div", { role: "status", className: "ds-actions" },
            "Submitting for review\u2026 ",
            React.createElement("progress", { "aria-label": "Uploading PDF" })),
        submitted > 0 && React.createElement("div", { className: "dm-note", role: "status" },
            React.createElement("strong", null, manager ? 'Your submission is ready for manager verification.' : 'Your artifact document has been submitted successfully and is awaiting manager approval.'),
            items.length > 1 && React.createElement("span", null,
                submitted,
                " of ",
                items.length,
                " submitted"),
            React.createElement("div", { className: "ds-actions" },
                React.createElement(Link, { className: "ds-button ds-primary", to: back }, manager ? 'Open approval queue' : 'View my uploads'),
                full && React.createElement("button", { type: "button", className: "ds-button", onClick: reset }, "Submit another document"))),
        !full && React.createElement("div", { className: "ds-actions dm-footer" },
            React.createElement("button", { type: "submit", className: "ds-button ds-primary", disabled: !ready || busy }, busy ? 'Submitting…' : 'Submit for approval')));
}
function Entry({ item, current, update, request, folder, disabled, conflict, patch, remove }) {
    const { file, problem, validated, result, saving, error } = item;
    const id = update ? current?.artifact_id : undefined;
    // Editing the folder or choosing another artwork invalidates any pending check.
    React.useEffect(() => {
        if (!folder || problem || result || conflict || update && !id)
            return;
        const ctl = new AbortController();
        const timer = setTimeout(async () => {
            try {
                if (await file.slice(0, 5).text() !== '%PDF-')
                    throw Error('The selected file does not have a valid PDF signature.');
                await request(documentsApi + '/check', { method: 'POST', body: { filename: file.name, folder, artifact_id: id }, signal: ctl.signal });
                if (!ctl.signal.aborted)
                    patch({ validated: true, error: '' });
            }
            catch (e) {
                if (!ctl.signal.aborted)
                    patch({ validated: false, error: e.message });
            }
        }, 350);
        return () => { clearTimeout(timer); ctl.abort(); };
    }, [request, file, folder, id, problem, conflict, result, update, item.retry]);
    const message = problem || (!update && item.name.length > 160 ? 'Use an artifact name of up to 160 characters.' :
        conflict ? 'Each file in this submission needs a unique PDF filename and folder name.' : error);
    return React.createElement("section", { className: "dc-entry ds-stack" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("div", { className: "du-file" },
                React.createElement("span", { className: "du-paper" },
                    React.createElement(Glyph, { name: "documents" })),
                React.createElement("div", null,
                    React.createElement("strong", null, file.name),
                    React.createElement("small", null,
                        fileSize(file.size),
                        result && ' · Request #' + result.id))),
            result ? React.createElement("span", { className: "ds-tag", "data-tone": "warn" }, "Pending approval") :
                React.createElement("button", { type: "button", className: "ds-inline", disabled: disabled, onClick: remove, "aria-label": 'Remove ' + file.name }, "Remove")),
        !update && !result && !problem && React.createElement("div", { className: "dc-fields" },
            React.createElement("label", null,
                "Artifact name",
                React.createElement("input", { type: "text", maxLength: 160, required: true, disabled: disabled, value: item.name, onChange: e => patch({ name: e.target.value }) })),
            React.createElement("label", null,
                "Artifact folder name",
                React.createElement("input", { type: "text", maxLength: 100, required: true, disabled: disabled, value: item.folder, onChange: e => patch({ folder: e.target.value, validated: false, error: '', retry: (item.retry || 0) + 1 }) }))),
        !result && (message ? React.createElement("div", { role: "alert", className: "ds-error ds-row" },
            React.createElement("p", null, message),
            !problem && !conflict && !validated && React.createElement("button", { className: "ds-button", type: "button", disabled: disabled, onClick: () => patch({ retry: (item.retry || 0) + 1, error: '' }) }, "Check again")) :
            React.createElement("p", { className: "ds-muted", role: "status" }, saving ? 'Uploading and validating PDF…' : !folder ?
                (update ? 'Select the artifact to update.' : 'Enter a folder name.') : validated ? 'Name check passed.' : 'Checking names…')));
}
