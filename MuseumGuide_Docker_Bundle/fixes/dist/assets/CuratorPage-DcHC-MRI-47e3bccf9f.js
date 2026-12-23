import { r as React, L as Link } from "./index-EerCaxE5-47e3bccf9f.js";
import { StaffOnly, Glyph, AddDocument, Refresh, Notice, useListing } from "./desk-47e3bccf9f.js";
import { Uploads } from "./uploads-47e3bccf9f.js";
import { Documents } from "./documents-47e3bccf9f.js";
export default function CuratorPage() { return React.createElement(StaffOnly, { component: Curator }); }
function Curator({ identity, request }) {
    const manager = identity.role === 'MANAGER';
    const [revision, reload] = React.useReducer(n => n + 1, 0);
    const list = useListing(request, '/api/curator/uploads', revision, 30000);
    return React.createElement("div", { className: "desk" },
        React.createElement("div", { className: "ds-curator ds-stack" },
            manager && React.createElement(Link, { className: "ds-back", to: "/manager?section=documents" },
                React.createElement(Glyph, { name: "left", size: 17 }),
                "Documents"),
            React.createElement("div", { className: "ds-heading" },
                React.createElement("div", null,
                    React.createElement("h1", null, manager ? 'All uploads' : 'My uploads'),
                    React.createElement("p", { className: "ds-muted" }, manager ? 'Manage documents from all museum staff.' : 'Track review decisions and see when your PDFs are ready for questions.')),
                React.createElement("div", { className: "ds-actions" },
                    React.createElement(Refresh, { onClick: reload, busy: list.busy }),
                    React.createElement(AddDocument, null))),
            React.createElement(Documents, { manager: manager, request: request, revision: revision, reload: reload }),
            React.createElement(Notice, { state: list }),
            !!list.data?.items?.length && React.createElement(React.Fragment, null,
                React.createElement("h2", null, "Upload log"),
                React.createElement(Uploads, { manager: manager, items: list.data.items, request: request, onChanged: reload }))));
}
