// Shared by the shell and lazy-loaded pages. Resolve React only when rendering.
import { r as React, L as Link, c as useLocation } from "./index-EerCaxE5-341e1018fc.js";
import { folderPath } from "./museum-api-341e1018fc.js";
const paths = {
    home: 'M3 10 12 3l9 7v11h-6v-7H9v7H3Z',
    museum: 'M2 8 12 3l10 5v1H2ZM3 19h18M1 22h22M5 11v6m4-6v6m6-6v6m4-6v6',
    user: 'M16 7.5a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4.5 21v-1.5c0-3 3-5 7.5-5s7.5 2 7.5 5V21',
    moon: 'M21 14.1A9.2 9.2 0 0 1 9.9 3a9.2 9.2 0 1 0 11.1 11.1Z',
    sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4',
    bookmark: 'M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4Z',
    scan: 'M3 8V4a1 1 0 0 1 1-1h4m8 0h4a1 1 0 0 1 1 1v4m0 8v4a1 1 0 0 1-1 1h-4m-8 0H4a1 1 0 0 1-1-1v-4M7 7h3v3H7Zm7 0h3v3h-3ZM7 14h3v3H7Zm7 0h.1m2.9 0v3h-3',
    left: 'M20 12H4m7-7-7 7 7 7', right: 'M4 12h16m-7-7 7 7-7 7', diag: 'M5 19 19 5M6 5h13v13',
    close: 'M5 5l14 14M5 19 19 5', expand: 'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',
    search: 'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM16 16l5 5',
    chat: 'M6 18H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-8l-5 4ZM8 9h8m-8 4h5',
    like: 'M3 10h4v11H3zM7 10l4-4 1-4h1a2 2 0 0 1 2 2v5h5a2 2 0 0 1 2 2l-2 8a2 2 0 0 1-2 2H7',
    dislike: 'M3 14h4V3H3zM7 14l4 4 1 4h1a2 2 0 0 0 2-2v-5h5a2 2 0 0 0 2-2l-2-8a2 2 0 0 0-2-2H7',
    photo: 'M3 4h18v16H3ZM3 17l5-5 3 3 4-5 6 7M10 8H9'
};
export function Icon({ name, size = 20, filled = false }) {
    return React.createElement("svg", { width: size, height: size, viewBox: "0 0 24 24", fill: filled ? 'currentColor' : 'none', stroke: "currentColor", strokeWidth: name === 'museum' ? 1.45 : 1.7, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": "true", focusable: "false" },
        React.createElement("path", { d: paths[name] }));
}
const key = 'museum.saved.v1';
let temporary;
function readSaved() {
    if (temporary)
        return temporary;
    try {
        const list = JSON.parse(localStorage.getItem(key) || '[]');
        if (Array.isArray(list))
            return list.filter(id => typeof id === 'string' && id.length <= 96 && !id.includes(','));
    }
    catch { }
    return [];
}
export function useSaved() {
    const [ids, setIds] = React.useState(readSaved);
    React.useEffect(() => {
        const sync = () => setIds(readSaved());
        window.addEventListener('museum:saved', sync);
        window.addEventListener('storage', sync);
        return () => {
            window.removeEventListener('museum:saved', sync);
            window.removeEventListener('storage', sync);
        };
    }, []);
    return ids;
}
function writeSaved(updated) {
    try {
        localStorage.setItem(key, JSON.stringify(updated));
        temporary = undefined;
    }
    catch {
        temporary = updated;
    }
    window.dispatchEvent(new Event('museum:saved'));
}
export function removeSaved(ids) {
    writeSaved(readSaved().filter(x => !ids.includes(x)));
}
function toggleSaved(id) {
    const ids = readSaved();
    writeSaved(ids.includes(id) ? ids.filter(x => x !== id) : [id, ...ids]);
}
export function SaveButton({ item, label = false }) {
    const saved = useSaved().includes(item.id);
    const action = saved ? 'Remove from saved' : 'Save artwork';
    return React.createElement("button", { type: "button", className: label ? 'mg-action mg-secondary' : 'mg-save', "aria-label": action + ' · ' + item.name, "aria-pressed": saved, title: action, onClick: () => toggleSaved(item.id) },
        React.createElement(Icon, { name: "bookmark", size: 18, filled: saved }),
        label && (saved ? 'Saved' : 'Save'));
}
export function VisitorNav({ onNavigate }) {
    const { pathname } = useLocation();
    const count = useSaved().length;
    return React.createElement("nav", { className: "mg-nav", "aria-label": "Visit" },
        [['/', 'Home'], ['/collection', 'Collection'], ['/saved', 'Saved']].map(([url, title]) => React.createElement(Link, { key: url, to: url, onClick: onNavigate, "aria-current": pathname === url || (url === '/collection' && pathname.startsWith('/artifact/')) ? 'page' : undefined },
            !onNavigate && React.createElement(Icon, { name: url === '/' ? 'home' : url === '/collection' ? 'museum' : 'bookmark', size: 21 }),
            title,
            url === '/saved' && count > 0 && React.createElement("small", null, count))),
        onNavigate && /MuseumLens\/2/.test(navigator.userAgent) && React.createElement(React.Fragment, null,
            React.createElement("a", { onClick: onNavigate, href: "/_lens/manual" }, "Enter folder code"),
            React.createElement("a", { onClick: onNavigate, href: "/_lens/settings" }, "Server settings")));
}
export function credit(item) {
    const name = String(item.maker || item.place || item.kind || '').replace(/\s*\([^)]*\)\s*$/, '').trim();
    return [name, item.date].filter(Boolean).join(', ');
}
export function NoPicture() {
    return React.createElement("span", { className: "mg-missing" },
        React.createElement(Icon, { name: "photo", size: 25 }),
        "No picture available");
}
export function Picture({ src, ...props }) {
    const [failed, setFailed] = React.useState(null);
    return !src?.trim() || src === failed ? React.createElement(NoPicture, null) : React.createElement("img", { src: src, alt: "", onError: () => setFailed(src), ...props });
}
export function GalleryCard({ item, priority = false }) {
    const { pathname, search } = useLocation();
    return React.createElement("article", { className: "mg-card" },
        React.createElement(Link, { to: '/artifact/' + encodeURIComponent(item.id), state: { fromList: pathname + search } },
            React.createElement("div", { className: "mg-thumb" },
                React.createElement(Picture, { loading: priority ? 'eager' : 'lazy', src: item.image_url, "data-work": item.id })),
            React.createElement("h3", null, item.name),
            React.createElement("p", null, credit(item) || item.id),
            item.summary && React.createElement("p", { className: "mg-summary" }, item.summary)),
        React.createElement(SaveButton, { item: item }));
}
export function GalleryGrid({ items }) {
    return React.createElement("div", { className: "mg-grid" }, items.map((item, i) => React.createElement(GalleryCard, { item: item, key: item.id, priority: i < 4 })));
}
// A list request never opens a guide session or records a scan.
export async function catalogue(params, signal) {
    const result = await fetch('/api/artifacts?' + new URLSearchParams(params), { signal });
    if (!result.ok)
        throw Error('Collection unavailable');
    const data = await result.json();
    if (!Array.isArray(data.items) || !Number.isInteger(data.total))
        throw Error('Invalid collection response');
    return data;
}
export async function selectedWorks(ids, signal) {
    const items = [];
    for (let i = 0; i < ids.length; i += 48) {
        const page = await catalogue({ ids: ids.slice(i, i + 48).join(','), limit: 48 }, signal);
        items.push(...page.items);
    }
    return items;
}
// Authenticated workspaces get a short header. Account actions are shared
// with the public guide and keep using the same session and theme.
export function StaffHeader({ identity, dark, toggle, logout }) {
    const node = React.useRef();
    const { pathname } = useLocation();
    const manager = identity.role === 'MANAGER';
    const root = manager ? '/manager' : '/curator';
    const name = identity.display_name || identity.username || (manager ? 'Manager' : 'Curator');
    const initials = name.split(/\s+/).slice(0, 2).map(word => word[0]).join('').toUpperCase();
    React.useEffect(() => {
        const outside = event => { if (!node.current.contains(event.target))
            node.current.open = false; };
        document.addEventListener('pointerdown', outside);
        return () => document.removeEventListener('pointerdown', outside);
    }, []);
    React.useEffect(() => { node.current.open = false; }, [pathname]);
    return React.createElement("header", { className: "ds-header" },
        React.createElement("div", { className: "ds-bar" },
            React.createElement(Link, { className: "brand", to: root },
                React.createElement(Icon, { name: "museum", size: 30 }),
                React.createElement("span", null, "Museum Guide")),
            React.createElement(Link, { to: "/", className: "ds-site" },
                "Visitor guide ",
                React.createElement(Icon, { name: "diag", size: 15 })),
            React.createElement("button", { type: "button", className: "theme", "aria-label": "Toggle color theme", "aria-pressed": dark, onClick: toggle },
                React.createElement(Icon, { name: dark ? 'sun' : 'moon' })),
            React.createElement("details", { className: "ds-account", ref: node, onKeyDown: e => {
                    if (e.key === 'Escape') {
                        node.current.open = false;
                        node.current.querySelector('summary').focus();
                    }
                } },
                React.createElement("summary", { "aria-label": 'Account menu for ' + name },
                    React.createElement("span", { className: "ds-avatar" }, initials),
                    React.createElement("span", { className: "ds-person" },
                        name,
                        React.createElement("small", null, manager ? 'Manager' : 'Curator')),
                    React.createElement("svg", { width: "16", height: "16", viewBox: "0 0 16 16", "aria-hidden": "true" },
                        React.createElement("path", { d: "m4 6 4 4 4-4", stroke: "currentColor", strokeWidth: "1.5", fill: "none" }))),
                React.createElement("div", { className: "ds-pop" },
                    React.createElement("strong", null, name),
                    pathname !== root && React.createElement(Link, { to: root }, manager ? 'Dashboard' : 'Folders'),
                    React.createElement(Link, { to: "/", className: "ds-mobile-site" }, "Visitor guide"),
                    identity.auth_enabled && React.createElement(Link, { to: "/change-password" }, "Change password"),
                    React.createElement("button", { type: "button", onClick: () => { node.current.open = false; logout(); } }, "Log out")))));
}
export function FolderQR({ id, name, revision = 0 }) {
    const [error, setError] = React.useState(false);
    const url = folderPath(id) + '/qr' + (revision ? '?v=' + revision : '');
    const [failed, fail] = React.useState('');
    async function print() {
        if (/MuseumLens\/2/.test(navigator.userAgent)) {
            location.assign('/_lens/print/' + encodeURIComponent(id));
            return;
        }
        setError(false);
        const card = new Image();
        card.src = url;
        card.className = 'mg-print-card';
        try {
            await card.decode();
            document.body.append(card);
            window.addEventListener('afterprint', () => card.remove(), { once: true });
            window.print();
        }
        catch {
            card.remove();
            setError(true);
        }
    }
    return React.createElement("div", { className: "mg-folder-code" },
        failed === url ? React.createElement("p", { role: "alert" },
            "Could not load this QR code. ",
            React.createElement("button", { className: "mg-link", type: "button", onClick: () => fail('') }, "Try again")) :
            React.createElement("img", { loading: "lazy", src: url, alt: 'Folder QR code for ' + name, onError: () => fail(url) }),
        React.createElement("span", { className: "mg-qr-actions" },
            React.createElement("a", { className: "mg-link", href: url, download: id + '.png' }, "Download QR code"),
            React.createElement("button", { className: "mg-link", type: "button", onClick: print }, "Print QR code"),
            error && React.createElement("span", { role: "alert" }, "QR unavailable. Try again.")));
}
