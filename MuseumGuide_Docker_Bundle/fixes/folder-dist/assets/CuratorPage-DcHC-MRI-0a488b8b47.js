import { r as React, L as Link, c as useLocation } from "./index-EerCaxE5-0a488b8b47.js";
import { StaffOnly, Glyph, AddDocument, Refresh } from "./desk-0a488b8b47.js";
import { Folders } from "./folders-0a488b8b47.js";
export default function CuratorPage() { return React.createElement(StaffOnly, { component: Curator }); }
function Curator({ identity, request }) {
    const manager = identity.role === 'MANAGER';
    const [revision, reload] = React.useReducer(n => n + 1, 0);
    const folderId = new URLSearchParams(useLocation().search).get('folder');
    return React.createElement("div", { className: "desk" },
        React.createElement("div", { className: "ds-curator ds-stack" },
            manager && React.createElement(Link, { className: "ds-back", to: "/manager?section=documents" },
                React.createElement(Glyph, { name: "left", size: 17 }),
                "Manager dashboard"),
            React.createElement("div", { className: "ds-heading" },
                React.createElement("div", null,
                    React.createElement("h1", null, "Folders"),
                    React.createElement("p", { className: "ds-muted" }, "Each artifact has one folder and one QR code for all its approved documents.")),
                React.createElement("div", { className: "ds-actions" },
                    React.createElement(Refresh, { onClick: reload }),
                    React.createElement(AddDocument, { folderId: folderId }))),
            React.createElement(Folders, { manager: manager, request: request, revision: revision, reload: reload })));
}
