import { r as React, L as Link, b as useIdentity, a as http } from "./index-EerCaxE5-0a488b8b47.js";
import { Icon } from "./gallery-0a488b8b47.js";
const paths = {
    overview: 'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
    documents: 'M6 3h8l5 5v13H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM14 3v6h5M9 13h6m-6 4h5',
    users: 'M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM2 21v-2a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v2M17 4a4 4 0 0 1 0 8m3 3a5 5 0 0 1 2 4v2',
    reports: 'M5 22V4c6-5 9 4 16-1v11c-7 5-10-4-16 1',
    knowledge: 'M3 5c3-2 6-2 9 0 3-2 6-2 9 0v15c-3-2-6-2-9 0-3-2-6-2-9 0zM12 5v15',
    analytics: 'M3 20h18M5 16v-5m7 5V4m7 12V8',
    clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
    refresh: 'M20 9a8.4 8.4 0 1 0 .3 5M20 4v5h-5',
    down: 'm6 9 6 6 6-6', next: 'm9 6 6 6-6 6',
    plus: 'M12 4v16M4 12h16',
    calendar: 'M4 5h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1ZM7 3v4m10-4v4M3 10h18',
    download: 'M12 3v12m-5-5 5 5 5-5M4 16v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4',
    activity: 'M2 12h5l3-9 5 18 3-9h4',
    check: 'm4 12 5 5L20 6', menu: 'M4 6h16M4 12h16M4 18h16'
};
export function Glyph({ name, size = 19 }) {
    return paths[name] ? React.createElement("svg", { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: "1.7", strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": "true" },
        React.createElement("path", { d: paths[name] })) : React.createElement(Icon, { name: name, size: size });
}
export function dateLabel(raw, full = true) {
    if (!raw)
        return '—';
    // SQL datetimes are UTC without an offset. The API's period boundaries also use UTC.
    const value = String(raw).replace(' ', 'T');
    const date = new Date(/T/.test(value) && !/(Z|[+-]\d\d:\d\d)$/.test(value) ? value + 'Z' : value);
    return Number.isNaN(+date) ? raw : date.toLocaleString('en-GB', { day: 'numeric', month: 'short', ...(full ? { year: 'numeric', hour: '2-digit', minute: '2-digit' } : { timeZone: 'UTC' }) });
}
export const count = value => value == null ? '—' : Number(value).toLocaleString('en-GB');
export function StaffOnly({ manager = false, component: Page }) {
    const auth = useIdentity();
    const { identity, loading, refresh } = auth;
    const request = React.useCallback(async (path, { method = 'GET', body, signal } = {}) => {
        const res = await http(path, { method, signal, cache: 'no-store', ...(body instanceof FormData ? { body } : body !== undefined ?
                { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) });
        if (res.status === 401)
            await refresh();
        const data = res.status === 204 ? {} : await res.json().catch(() => null);
        if (!res.ok || !data) {
            const detail = data?.message || data?.detail;
            const message = res.status === 429 ? 'Too many requests. Please wait a minute and retry.' :
                Array.isArray(detail) ? detail.map(field => field.msg).join(' ') :
                    typeof detail === 'string' ? detail : 'Could not reach the museum service. Please retry.';
            throw Object.assign(new Error(message), { status: res.status });
        }
        return data;
    }, [refresh]);
    if (loading)
        return React.createElement("div", { className: "skeleton", role: "status" }, "Checking access\u2026");
    const allowed = identity?.role === 'MANAGER' || (!manager && identity?.role === 'CURATOR');
    if (!allowed)
        return React.createElement("section", { className: "access-page" },
            React.createElement("h1", null, manager ? 'Manager access' : 'Staff access'),
            React.createElement("p", null, manager ? 'Sign in as a manager to view this dashboard.' : 'Sign in as a curator or manager to manage uploads.'),
            React.createElement(Link, { to: "/login" }, "Sign in"));
    return React.createElement(Page, { key: identity.id || identity.username, ...auth, request: request });
}
// Only the current query may replace its result. A background refresh keeps
// the last snapshot visible, but a new date range clears unrelated data.
export function useListing(request, path, revision, interval = 0) {
    const [state, set] = React.useState({});
    React.useEffect(() => {
        if (!path)
            return;
        const ctl = new AbortController();
        let timer;
        async function load() {
            set(last => ({ ...last, busy: true }));
            try {
                const data = await request(path, { signal: ctl.signal });
                if (!ctl.signal.aborted)
                    set({ path, data, updated: new Date() });
            }
            catch (e) {
                if (!ctl.signal.aborted)
                    set(last => ({ ...(last.path === path ? last : {}), path, error: e.message, busy: false }));
            }
            if (interval && !ctl.signal.aborted)
                timer = setTimeout(load, interval);
        }
        load();
        return () => { ctl.abort(); clearTimeout(timer); };
    }, [request, path, revision, interval]);
    return state.path === path ? state : { busy: true };
}
export function Refresh({ onClick, busy }) {
    return React.createElement("button", { className: "ds-button ds-reload", onClick: onClick, disabled: !!busy, "aria-label": "Refresh", title: "Refresh" },
        React.createElement(Glyph, { name: "refresh", size: 18 }));
}
export function AddDocument({ folderId }) {
    return React.createElement(Link, { to: '/add-document' + (folderId ? '?folder=' + encodeURIComponent(folderId) : ''), className: "ds-button ds-primary" },
        React.createElement(Glyph, { name: "plus", size: 18 }),
        "Add document");
}
export function folderLink(manager, folderId) {
    const base = manager ? '/manager?section=documents' : '/curator';
    return folderId ? base + (manager ? '&' : '?') + 'folder=' + encodeURIComponent(folderId) : base;
}
export function Dialog({ title, busy, close, children }) {
    const heading = React.useId();
    const dialog = React.useRef();
    React.useEffect(() => {
        const node = dialog.current;
        node.showModal();
        return () => node.close();
    }, []);
    return React.createElement("dialog", { ref: dialog, className: "dm-dialog dc-dialog", "aria-labelledby": heading, onCancel: event => { event.preventDefault(); if (!busy)
            close(); } },
        React.createElement("div", { className: "ds-stack" },
            React.createElement("h2", { id: heading }, title),
            children));
}
export function Notice({ state }) {
    if (state.error)
        return React.createElement("p", { role: "alert", className: "ds-error" },
            state.error,
            state.data ? ' Showing the last available data.' : '');
    return !state.data ? React.createElement("div", { className: "ds-panel ds-muted", role: "status" }, "Loading\u2026") : null;
}
export function SimpleTable({ caption, items = [], columns }) {
    if (!items.length)
        return React.createElement("p", { className: "ds-muted ds-blank" }, "No records for this period.");
    return React.createElement("div", { className: "ds-scroll", tabIndex: 0, role: "region", "aria-label": caption },
        React.createElement("table", { className: "ds-table" },
            React.createElement("caption", { className: "sr-only" }, caption),
            React.createElement("thead", null,
                React.createElement("tr", null, columns.map(([k, label]) => React.createElement("th", { key: k, scope: "col" }, label)))),
            React.createElement("tbody", null, items.map((row, i) => React.createElement("tr", { key: row.id ?? i }, columns.map(([key, , format]) => React.createElement("td", { key: key }, format ? format(row[key], row) : row[key] ?? '—')))))));
}
export function Fold({ title, total, children }) {
    return React.createElement("details", { className: "ds-panel ds-fold" },
        React.createElement("summary", null,
            title,
            total != null && React.createElement("span", { className: "ds-total" }, count(total)),
            React.createElement(Glyph, { name: "down" })),
        React.createElement("div", null, children));
}
