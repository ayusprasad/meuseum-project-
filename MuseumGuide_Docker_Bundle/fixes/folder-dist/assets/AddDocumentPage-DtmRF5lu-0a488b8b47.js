import { r as React, L as Link, c as useLocation } from './index-EerCaxE5-0a488b8b47.js';
import { StaffOnly, Glyph, Notice, useListing, folderLink } from './desk-0a488b8b47.js';
import { foldersPath, documentsPath } from './museum-api-0a488b8b47.js';
import { FolderEditor } from './folders-0a488b8b47.js';
export default function AddDocumentPage() { return React.createElement(StaffOnly, { component: Intake }); }
function Intake({ identity, request }) {
    const manager = identity.role === 'MANAGER';
    const initial = new URLSearchParams(useLocation().search).get('folder') || '';
    const [target, choose] = React.useState(initial);
    const [revision, reload] = React.useReducer(x => x + 1, 0);
    const catalog = useListing(request, foldersPath, revision);
    const [creating, create] = React.useState(false);
    const [busy, working] = React.useState(false);
    const [items, set] = React.useState([]);
    const [dragging, highlight] = React.useState(false);
    const running = React.useRef(false);
    const pending = items.filter(item => !item.result);
    const submitted = items.length - pending.length;
    const full = items.length > 0 && !pending.length;
    const folders = catalog.data?.items || [];
    const current = folders.find(row => row.folder_id === target);
    const back = folderLink(manager, initial);
    const ready = current && pending.length > 0 && pending.every(row => !row.problem && !row.checking);
    function patch(item, edits) {
        set(rows => rows.map(row => row.file === item.file ? { ...row, ...edits } : row));
    }
    function pick(files) {
        if (!files.length || running.current)
            return;
        const added = Array.from(files, file => ({ file, id: '', checking: true }));
        set(rows => rows.concat(added));
        // The browser reads only the signature. FormData passes each File to fetch directly.
        for (const item of added) {
            const file = item.file;
            if (!/\.pdf$/i.test(file.name.trim()) || file.type && !['application/pdf', 'application/octet-stream'].includes(file.type)) {
                patch(item, { checking: false, problem: 'Choose a PDF file.' });
                continue;
            }
            file.slice(0, 5).text().then(header => patch(item, { checking: false, problem: header === '%PDF-' ? '' : 'Missing PDF header.' }))
                .catch(() => patch(item, { checking: false, problem: 'Could not read the file.' }));
        }
    }
    async function submit(event) {
        event.preventDefault();
        if (!ready || running.current)
            return;
        running.current = true;
        working(true);
        try {
            for (const item of pending) {
                const body = new FormData();
                body.set('file', item.file);
                if (item.id.trim())
                    body.set('doc_id', item.id.trim());
                patch(item, { saving: true, error: '' });
                try {
                    const result = await request(documentsPath(target), { method: 'POST', body });
                    patch(item, { result, saving: false });
                }
                catch (e) {
                    patch(item, { saving: false, error: e.message });
                    if ([401, 403, 429].includes(e.status))
                        break;
                }
            }
        }
        finally {
            running.current = false;
            working(false);
        }
    }
    return React.createElement("div", { className: "desk" },
        React.createElement("div", { className: "ds-curator ds-stack dc-intake" },
            React.createElement(Link, { to: back, className: "ds-back" },
                React.createElement(Glyph, { name: "left", size: 16 }),
                initial ? 'Back to folder' : 'All folders'),
            React.createElement("div", null,
                React.createElement("h1", null, "Add a document"),
                React.createElement("p", { className: "ds-muted" }, "Choose a folder and add the PDFs that describe this artifact. A manager reviews each file.")),
            React.createElement(Notice, { state: catalog }),
            catalog.error && React.createElement("button", { className: "ds-button", onClick: reload }, "Retry"),
            catalog.data && React.createElement("form", { className: "ds-stack ds-panel dc-form", onSubmit: submit, "aria-busy": busy },
                React.createElement("div", { className: "ds-row" },
                    React.createElement("label", { className: "dc-target" },
                        "Artifact folder",
                        React.createElement("select", { required: true, disabled: busy || !!submitted, value: target, onChange: e => choose(e.target.value) },
                            React.createElement("option", { value: "" }, folders.length ? 'Select a folder' : 'Create a folder first'),
                            folders.map(row => React.createElement("option", { key: row.folder_id, value: row.folder_id },
                                row.display_name,
                                " \u00B7 ",
                                row.folder_name)))),
                    !submitted && React.createElement("button", { className: "ds-button", type: "button", disabled: busy, onClick: () => create(true) }, "New folder")),
                React.createElement("div", { hidden: full, className: "dc-drop", "data-active": dragging, onDragOver: event => { event.preventDefault(); highlight(true); }, onDragLeave: () => highlight(false), onDrop: event => { event.preventDefault(); highlight(false); pick(event.dataTransfer.files); } },
                    React.createElement(Glyph, { name: "upload", size: 25 }),
                    React.createElement("label", { className: "ds-button", htmlFor: "document-files" }, "Select PDF files"),
                    React.createElement("input", { type: "file", id: "document-files", accept: ".pdf,application/pdf", multiple: true, disabled: busy, "aria-describedby": "document-file-help", onChange: event => { pick(event.target.files); event.target.value = ''; } }),
                    React.createElement("p", { className: "ds-muted", id: "document-file-help" }, "Or drop PDFs here. Leave IDs blank to generate them automatically.")),
                items.map((item, i) => React.createElement("div", { key: i, className: "ds-row dc-entry" },
                    React.createElement("div", null,
                        React.createElement("strong", null, item.file.name),
                        React.createElement("small", null, item.result?.stored_filename || (item.saving ? 'Uploading…' : item.checking ? 'Checking file…' : Math.ceil(item.file.size / 1024).toLocaleString() + ' KB')),
                        (item.problem || item.error) && React.createElement("p", { role: "alert", className: "dc-bad" }, item.problem || item.error)),
                    item.result ? React.createElement("span", { className: "ds-tag", "data-tone": "warn" }, "Pending approval") :
                        React.createElement("div", { className: "ds-actions" },
                            !item.problem && React.createElement("label", null,
                                "Document ID (optional)",
                                React.createElement("input", { value: item.id, pattern: "[A-Za-z0-9]{1,64}", title: "Use up to 64 letters or digits.", disabled: busy, onChange: e => patch(item, { id: e.target.value, error: '' }) })),
                            React.createElement("button", { type: "button", className: "ds-icon", "aria-label": 'Remove ' + item.file.name, disabled: busy, onClick: () => set(rows => rows.filter(row => row !== item)) },
                                React.createElement(Glyph, { name: "close" }))))),
                busy && React.createElement("div", { role: "status", className: "ds-actions" },
                    "Submitting for review\u2026 ",
                    React.createElement("progress", { "aria-label": "Uploading PDF" })),
                submitted > 0 && React.createElement("div", { className: "dm-note", role: "status" },
                    React.createElement("strong", null,
                        submitted,
                        " of ",
                        items.length,
                        " submitted for approval."),
                    React.createElement("div", { className: "ds-actions" },
                        React.createElement(Link, { className: "ds-button ds-primary", to: folderLink(manager, target) }, "View folder"),
                        full && React.createElement("button", { type: "button", className: "ds-button", onClick: () => set([]) }, "Add more documents"))),
                !full && React.createElement("div", { className: "ds-actions dm-footer" },
                    React.createElement("button", { type: "submit", className: "ds-button ds-primary", disabled: !ready || busy }, busy ? 'Submitting…' : 'Submit for approval'))),
            creating && React.createElement(FolderEditor, { action: "create", request: request, close: () => create(false), done: result => { create(false); reload(); choose(result.folder_id); } })));
}
