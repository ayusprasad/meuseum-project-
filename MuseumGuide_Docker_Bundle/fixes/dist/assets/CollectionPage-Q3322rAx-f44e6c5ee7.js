import { r as React, L as Link, c as useLocation, u as useNavigate } from "./index-EerCaxE5-f44e6c5ee7.js";
import { GalleryGrid, Icon, useSaved, removeSaved, catalogue, selectedWorks } from "./gallery-f44e6c5ee7.js";
export default function Collection() {
    const location = useLocation();
    const saved = location.pathname === '/saved';
    const ids = useSaved();
    const key = saved ? ids.join(',') : '';
    const navigate = useNavigate();
    const query = (new URLSearchParams(location.search).get('search') || '').slice(0, 200);
    const [search, setSearch] = React.useState(query);
    const [result, show] = React.useState({ items: [], total: 0 });
    const [offset, more] = React.useState(0);
    const [busy, loading] = React.useState(true);
    const [error, fail] = React.useState(false);
    const [attempt, retry] = React.useState(0);
    const field = React.useRef();
    // Keep typing synchronous even while a router transition is pending.
    const latest = React.useRef(query);
    React.useEffect(() => {
        if (query !== latest.current && query === (new URLSearchParams(window.location.search).get('search') || '')) {
            latest.current = query;
            setSearch(query);
            more(0);
        }
    }, [query]);
    React.useEffect(() => {
        loading(true);
        fail(false);
        const req = new AbortController();
        const timeout = setTimeout(async () => {
            try {
                if (saved) {
                    const items = await selectedWorks(key ? key.split(',') : [], req.signal);
                    if (!req.signal.aborted)
                        show({ items, total: items.length });
                }
                else {
                    const page = await catalogue({ search: search.trim(), offset, limit: 24 }, req.signal);
                    if (!req.signal.aborted)
                        show(last => offset ? { ...page, items: last.items.concat(page.items) } : page);
                }
            }
            catch {
                if (!req.signal.aborted)
                    fail(true);
            }
            finally {
                if (!req.signal.aborted)
                    loading(false);
            }
        }, !saved && search && !offset ? 250 : 0);
        return () => { clearTimeout(timeout); req.abort(); };
    }, [offset, search, saved, key, attempt]);
    // Revalidate the visible range together so inserts cannot shift page boundaries.
    React.useEffect(() => {
        if (busy || saved)
            return;
        const req = new AbortController();
        let checking = false;
        async function refresh() {
            if (checking || document.hidden)
                return;
            checking = true;
            try {
                const items = [];
                let total = 0;
                for (let start = 0; start <= offset; start += 24) {
                    const page = await catalogue({ search: search.trim(), offset: start, limit: 24 }, req.signal);
                    items.push(...page.items);
                    total = page.total;
                    if (items.length >= total)
                        break;
                }
                if (req.signal.aborted)
                    return;
                fail(false);
                show(old => old.total === total && JSON.stringify(old.items) === JSON.stringify(items) ? old : { items, total });
            }
            catch { /* Keep the last successful page while offline. */ }
            finally {
                checking = false;
            }
        }
        const timer = setInterval(refresh, 12000);
        window.addEventListener('focus', refresh);
        document.addEventListener('visibilitychange', refresh);
        return () => {
            clearInterval(timer);
            req.abort();
            window.removeEventListener('focus', refresh);
            document.removeEventListener('visibilitychange', refresh);
        };
    }, [busy, saved, offset, search]);
    function change(value) {
        latest.current = value;
        setSearch(value);
        navigate({ pathname: '/collection', search: value ? '?search=' + encodeURIComponent(value) : '' }, { replace: true });
        more(0);
        show({ items: [], total: 0 });
    }
    const { items, total } = result;
    const unavailable = saved && !busy && !error ? ids.filter(id => !items.some(item => item.id === id)) : [];
    return React.createElement("section", { className: "mg-section mg-collection" },
        React.createElement("div", { className: "mg-title-row" },
            React.createElement("div", null,
                React.createElement("h1", null, saved ? 'Saved artworks' : 'Collection'),
                React.createElement("p", { "aria-live": "polite" }, saved ? 'Bookmarks are stored in this browser.' : busy && !items.length ? 'Looking up artworks…' : error ? '' : total.toLocaleString() + ' ' + (total === 1 ? 'artwork' : 'artworks'))),
            !saved && React.createElement("div", { className: "mg-search", role: "search" },
                React.createElement(Icon, { name: "search", size: 22 }),
                React.createElement("input", { type: "search", ref: field, "aria-label": "Search the collection", autoComplete: "off", placeholder: "Search by title, artist, place or ID", value: search, maxLength: 200, onChange: event => change(event.target.value) }),
                search && React.createElement("button", { type: "button", "aria-label": "Clear search", onClick: () => { change(''); field.current.focus(); } },
                    React.createElement(Icon, { name: "close", size: 18 })))),
        unavailable.length > 0 && React.createElement("p", { className: "mg-unavailable" },
            unavailable.length,
            " unavailable. ",
            React.createElement("button", { className: "mg-link", onClick: () => removeSaved(unavailable) }, "Remove unavailable bookmarks")),
        items.length > 0 && React.createElement(GalleryGrid, { items: items }),
        busy && !items.length && React.createElement("div", { className: "mg-grid", "aria-label": "Loading artworks", role: "status" }, [1, 2, 3, 4].map(i => React.createElement("div", { className: "mg-thumb", key: i }))),
        !error && !busy && !items.length && React.createElement("div", { className: "mg-empty" },
            React.createElement(Icon, { name: saved ? 'bookmark' : 'search', size: 32 }),
            React.createElement("h2", null, saved ? (ids.length ? 'Saved works are unavailable' : 'No saved artworks yet') : 'No artworks found'),
            React.createElement("p", null, saved ? 'Use the bookmark on an artwork to find it here later.' : 'Try another title, artist, place or ID.'),
            saved ? React.createElement(Link, { to: "/collection", className: "mg-action" },
                "Browse collection ",
                React.createElement(Icon, { name: "right" })) :
                search && React.createElement("button", { className: "mg-action", onClick: () => change('') }, "Clear search")),
        error ? React.createElement("div", { role: "alert", className: "mg-empty" },
            React.createElement("p", null, "We couldn\u2019t load the collection."),
            React.createElement("button", { className: "mg-action", onClick: () => retry(n => n + 1) }, "Try again")) :
            !saved && total > items.length && React.createElement("div", { className: "mg-more" },
                React.createElement("button", { className: "mg-action mg-secondary", disabled: busy, onClick: () => more(items.length) }, busy ? 'Loading…' : 'Show more artworks'),
                React.createElement("p", null,
                    items.length,
                    " of ",
                    total)));
}
