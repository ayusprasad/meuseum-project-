import { r as React, L as Link, c as useLocation, u as useNavigate } from './index-EerCaxE5-341e1018fc.js';
import { Dialog, Glyph, Notice, useListing, folderLink, count } from './desk-341e1018fc.js';
import { FolderQR, Picture } from './gallery-341e1018fc.js';
import { foldersPath, folderPath, documentsPath } from './museum-api-341e1018fc.js';
import { Documents, DocumentList } from './documents-341e1018fc.js';
const actions = {
    create: ['Create folder', 'Create folder'],
    edit: ['Edit folder', 'Save changes'],
    rotate: ['Regenerate QR code?', 'Regenerate', 'Printed codes and links for this folder will stop working. Replace the labels after saving.'],
    reindex: ['Reindex this folder?', 'Reindex', 'The guide will process all approved PDFs in this folder again.'],
    remove: ['Delete empty folder?', 'Delete folder', 'The folder and its QR code will be permanently removed.']
};
export function FolderEditor({ action, folder, request, done, close }) {
    const [busy, setBusy] = React.useState(false);
    const [error, fail] = React.useState('');
    const [name, rename] = React.useState(folder?.display_name || '');
    const [description, describe] = React.useState(folder?.description || '');
    const [title, submit, message] = actions[action];
    const editing = action === 'create' || action === 'edit';
    async function save(event) {
        event.preventDefault();
        if (busy || editing && !name.trim())
            return;
        setBusy(true);
        fail('');
        const body = editing ? { display_name: name.trim(), description: description.trim() } : undefined;
        const path = folder ? folderPath(folder.folder_id) : foldersPath;
        const suffix = { rotate: '/qr/regenerate', reindex: '/reindex' }[action] || '';
        const method = { edit: 'PATCH', remove: 'DELETE' }[action] || 'POST';
        try {
            const result = await request(path + suffix, { method, body });
            done(result);
        }
        catch (e) {
            fail(e.message);
        }
        finally {
            setBusy(false);
        }
    }
    return React.createElement(Dialog, { title: title, close: close, busy: busy },
        React.createElement("form", { className: "ds-stack dc-form", onSubmit: save },
            editing ? React.createElement(React.Fragment, null,
                React.createElement("label", null,
                    "Folder name",
                    React.createElement("input", { required: true, maxLength: 255, value: name, onChange: e => rename(e.target.value), disabled: busy })),
                React.createElement("label", null,
                    "Description (optional)",
                    React.createElement("textarea", { rows: "3", maxLength: 10000, value: description, onChange: e => describe(e.target.value), disabled: busy }))) : React.createElement(React.Fragment, null,
                React.createElement("b", null, folder.display_name),
                React.createElement("p", null, message)),
            error && React.createElement("p", { role: "alert", className: "ds-error" }, error),
            React.createElement("div", { className: "ds-actions dm-footer" },
                React.createElement("button", { type: "button", className: "ds-button", disabled: busy, onClick: close }, "Cancel"),
                React.createElement("button", { className: 'ds-button ds-primary' + (action === 'remove' ? ' dc-reject' : ''), disabled: busy || editing && !name.trim() }, busy ? 'Saving…' : submit))));
}
function FolderList({ manager, request, revision, reload }) {
    const list = useListing(request, foldersPath, revision, 30000);
    const [query, search] = React.useState('');
    const [showAll, expand] = React.useState(false);
    const [creating, create] = React.useState(false);
    const navigate = useNavigate();
    const rows = (list.data?.items || []).filter(folder => [folder.display_name, folder.description, folder.folder_name, folder.folder_id].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
    return React.createElement("section", { className: "ds-stack", "aria-label": "Artifact folders" },
        React.createElement("div", { className: "ds-row dc-search" },
            React.createElement("label", { className: "du-search" },
                React.createElement(Glyph, { name: "search", size: 17 }),
                React.createElement("input", { type: "search", placeholder: "Search folders", "aria-label": "Search folders", value: query, onChange: event => { search(event.target.value); expand(false); } })),
            React.createElement("button", { className: "ds-button", onClick: () => create(true) },
                React.createElement(Glyph, { name: "plus", size: 16 }),
                "New folder")),
        React.createElement(Notice, { state: list }),
        list.data && !rows.length && React.createElement("p", { className: "ds-panel ds-muted" }, query ? 'No matching folders.' : 'Create a folder for the first artifact to start adding PDFs.'),
        React.createElement("div", { className: "dc-folders" }, rows.slice(0, showAll ? rows.length : 12).map(folder => React.createElement(Link, { key: folder.folder_id, className: "ds-panel dc-card", to: folderLink(manager, folder.folder_id) },
            React.createElement(Picture, { src: folder.image_url, loading: "lazy" }),
            React.createElement("div", null,
                React.createElement("h3", null, folder.display_name),
                React.createElement("small", null, folder.folder_name),
                React.createElement("span", null,
                    count(folder.document_count),
                    " ",
                    folder.document_count === 1 ? 'document' : 'documents')),
            React.createElement(Glyph, { name: "next", size: 16 })))),
        rows.length > 12 && React.createElement("button", { className: "ds-button", onClick: () => expand(!showAll) }, showAll ? 'Show fewer' : 'Show all ' + count(rows.length) + ' folders'),
        creating && React.createElement(FolderEditor, { action: "create", request: request, close: () => create(false), done: result => { create(false); reload(); navigate(folderLink(manager, result.folder_id)); } }));
}
function FolderDetail({ id, manager, request, revision, reload }) {
    const folder = useListing(request, folderPath(id), revision);
    const docs = useListing(request, documentsPath(id), revision, 6000);
    const [action, choose] = React.useState('');
    const [qrVersion, setQR] = React.useState(0);
    const [notice, tell] = React.useState('');
    const navigate = useNavigate();
    const back = folderLink(manager);
    const item = folder.data;
    function done() {
        choose('');
        reload();
        if (action === 'remove') {
            navigate(back, { replace: true });
            return;
        }
        if (action === 'rotate')
            setQR(Date.now());
        tell({ rotate: 'The new QR code is ready to download.', reindex: 'Approved documents queued for indexing.', edit: 'Folder saved.' }[action]);
    }
    return React.createElement(React.Fragment, null,
        React.createElement(Link, { to: back, className: "ds-back" },
            React.createElement(Glyph, { name: "left", size: 16 }),
            "All folders"),
        React.createElement(Notice, { state: folder }),
        item && React.createElement(React.Fragment, null,
            React.createElement("section", { className: "ds-panel dc-folder" },
                React.createElement("div", { className: "ds-stack" },
                    React.createElement("div", null,
                        React.createElement("p", { className: "ds-muted" }, item.folder_name),
                        React.createElement("h2", null, item.display_name)),
                    item.description && React.createElement("p", null, item.description),
                    React.createElement("div", { className: "ds-actions" },
                        React.createElement(Link, { className: "ds-inline", to: '/artifact/' + encodeURIComponent(id) },
                            "Open guide ",
                            React.createElement(Glyph, { name: "diag", size: 16 }))),
                    manager && React.createElement("div", { className: "ds-actions" },
                        React.createElement("button", { className: "ds-button", onClick: () => choose('edit') }, "Edit folder"),
                        React.createElement("button", { className: "ds-button", onClick: () => choose('reindex') }, "Reindex folder"),
                        docs.data?.items?.length === 0 && React.createElement("button", { className: "ds-button dc-bad", onClick: () => choose('remove') }, "Delete folder")),
                    notice && React.createElement("p", { role: "status", className: "dm-note" }, notice)),
                React.createElement("div", { className: "dc-code" },
                    React.createElement(FolderQR, { id: id, name: item.display_name, revision: qrVersion }),
                    manager && React.createElement("button", { className: "ds-button", onClick: () => choose('rotate') },
                        React.createElement(Glyph, { name: "refresh", size: 16 }),
                        "Regenerate QR code"))),
            action && React.createElement(FolderEditor, { action: action, folder: item, request: request, close: () => choose(''), done: done }),
            React.createElement(Notice, { state: docs }),
            docs.data && React.createElement(DocumentList, { items: docs.data.items, manager: manager, request: request, reload: reload, folderId: id })));
}
export function Folders(props) {
    const params = new URLSearchParams(useLocation().search);
    const id = params.get('folder');
    const queue = params.has('requests');
    const back = folderLink(props.manager);
    React.useEffect(() => { window.scrollTo(0, 0); }, [id, queue]);
    if (id)
        return React.createElement(FolderDetail, { key: id, id: id, ...props });
    return React.createElement(React.Fragment, null,
        React.createElement("nav", { className: "ds-segment dc-tabs", "aria-label": "Document views" },
            React.createElement(Link, { "aria-current": !queue ? 'page' : undefined, to: back }, "Artifact folders"),
            React.createElement(Link, { "aria-current": queue ? 'page' : undefined, to: back + (props.manager ? '&' : '?') + 'requests=all' }, props.manager ? 'Approval queue' : 'My uploads')),
        queue ? React.createElement(Documents, { ...props }) : React.createElement(FolderList, { ...props }));
}
