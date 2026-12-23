import { r as React, L as Link, c as useLocation, u as useNavigate } from "./index-EerCaxE5-c6bdbeaca1.js";
import { StaffOnly, AddDocument, Refresh, Notice, Glyph, useListing, Fold, SimpleTable, count, dateLabel } from "./desk-c6bdbeaca1.js";
import { Uploads } from "./uploads-c6bdbeaca1.js";
import { Documents } from "./documents-c6bdbeaca1.js";
import { Reports, Users, AskDashboard } from "./management-c6bdbeaca1.js";
import { museumApi } from "./museum-api-c6bdbeaca1.js";
const sections = [
    ['overview', 'Overview', 'overview'], ['questions', 'Questions', 'chat'],
    ['documents', 'Documents', 'documents'], ['reports', 'Reports', 'reports'],
    ['users', 'Users', 'users'], ['knowledge', 'Knowledge', 'knowledge'],
    ['ask', 'Ask the dashboard', 'analytics']
];
const downloads = {
    overview: [['visitors_per_day', 'Daily visitors'], ['scan_feed', 'Recent scans'], ['recent_questions', 'Questions and answers'], ['unattended_artifacts', 'Least visited exhibits']],
    questions: [['failed_questions', 'Questions for review'], ['top_questions', 'Common questions'], ['recent_questions', 'Questions and answers']],
    documents: [['new_documents', 'Documents'], ['upload_outcomes', 'Upload outcomes']]
};
const day = 86400000;
const iso = value => new Date(value).toISOString().slice(0, 10);
const number = value => Number(value) || 0;
export default function ManagerPage() { return React.createElement(StaffOnly, { manager: true, component: Manager }); }
function Sections({ current, choose }) {
    const drawer = React.useRef();
    const toggle = React.useRef();
    function arrows(e) {
        const list = [...e.currentTarget.querySelectorAll('button')];
        const i = list.indexOf(e.target);
        const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: list.length - 1 }[e.key];
        if (next != null) {
            e.preventDefault();
            list[(next + list.length) % list.length].focus();
        }
    }
    const links = React.createElement("nav", { "aria-label": "Manager sections", onKeyDown: arrows }, sections.map(([key, label, icon]) => React.createElement("button", { key: key, "data-manager-tab": key, "aria-current": current === key ? 'page' : undefined, onClick: () => { drawer.current.close(); choose(key); } },
        React.createElement(Glyph, { name: icon }),
        label)));
    return React.createElement("aside", { className: "ds-sidebar" },
        React.createElement("div", { className: "ds-desktop" },
            React.createElement("p", null, "Management"),
            links),
        React.createElement("button", { ref: toggle, className: "ds-menu", "aria-label": "Open manager sections", "aria-haspopup": "dialog", onClick: () => { drawer.current.showModal(); drawer.current.querySelector('[aria-current]')?.focus(); } },
            React.createElement(Glyph, { name: "menu" }),
            "Manager menu",
            React.createElement(Glyph, { name: "down", size: 16 })),
        React.createElement("dialog", { className: "ds-drawer", "aria-label": "Manager sections", ref: drawer, onClose: () => toggle.current?.focus() },
            React.createElement("div", { className: "ds-row" },
                React.createElement("strong", null, "Management"),
                React.createElement("button", { className: "ds-icon", "aria-label": "Close menu", onClick: () => drawer.current.close() },
                    React.createElement(Glyph, { name: "close" }))),
            links));
}
function Export({ section, query }) {
    const menu = React.useRef();
    React.useEffect(() => {
        const close = e => { if (!menu.current.contains(e.target))
            menu.current.open = false; };
        document.addEventListener('pointerdown', close);
        return () => document.removeEventListener('pointerdown', close);
    }, []);
    return React.createElement("details", { className: "ds-export", ref: menu, onKeyDown: e => {
            if (e.key === 'Escape') {
                menu.current.open = false;
                menu.current.querySelector('summary').focus();
            }
        } },
        React.createElement("summary", { className: "ds-button", "aria-label": "Export CSV" },
            React.createElement(Glyph, { name: "download", size: 17 }),
            "Export",
            React.createElement(Glyph, { name: "down", size: 15 })),
        React.createElement("div", { className: "ds-pop" },
            React.createElement("strong", null, "Download CSV"),
            downloads[section].map(([id, label]) => React.createElement("a", { key: id, href: '/api/manager/export?section=' + id + '&' + query, onClick: () => { menu.current.open = false; } }, label))));
}
// The snapshot is the sole authority for all counters. Several stream events can
// describe one scan. Coalesce them, and never increment a historical period.
function useLive(active, reload) {
    const [status, set] = React.useState('Connecting');
    React.useEffect(() => {
        if (!active)
            return;
        if (!window.EventSource) {
            set('Periodic updates');
            return;
        }
        let timer, reconnecting = false;
        set('Connecting');
        const events = new EventSource('/api/manager/scans/stream');
        function change() {
            if (!timer)
                timer = setTimeout(() => { timer = null; reload(); }, 2000);
        }
        const online = () => { set('Live'); if (reconnecting)
            change(); reconnecting = false; };
        events.onopen = online;
        events.onerror = () => { set('Reconnecting'); reconnecting = true; };
        events.addEventListener('status', e => {
            try {
                if (JSON.parse(e.data).connected)
                    online();
                else
                    events.onerror();
            }
            catch { }
        });
        for (const event of ['documents', 'scan', 'qa'])
            events.addEventListener(event, change);
        return () => { events.close(); clearTimeout(timer); };
    }, [active, reload]);
    return status;
}
function Manager({ identity, request, refresh }) {
    const location = useLocation();
    const navigate = useNavigate();
    const params = new URLSearchParams(location.search);
    const [section, title] = sections.find(([id]) => id === params.get('section')) || sections[0];
    const period = ['today', '7d', '30d', 'custom'].includes(params.get('period')) ? params.get('period') : '7d';
    const from = params.get('from') || iso(Date.now() - 6 * day), to = params.get('to') || iso(Date.now());
    const [revision, reload] = React.useReducer(n => n + 1, 0);
    const [events, updateSnapshot] = React.useReducer(n => n + 1, 0);
    const ranged = Boolean(downloads[section]);
    const historical = period === 'custom' && (to < iso(Date.now()) || from > iso(Date.now()));
    const invalid = period === 'custom' && (!Number.isFinite(Date.parse(from) + Date.parse(to)) || to < from || Date.parse(to) - Date.parse(from) > 364 * day);
    const query = new URLSearchParams({ period, ...(period === 'custom' ? { from, to } : {}) }).toString();
    const list = useListing(request, ranged && !invalid ? '/api/manager/dashboard?' + query : null, revision + '/' + events, historical ? 0 : 30000);
    const live = useLive(ranged && !invalid && !historical, updateSnapshot);
    function update(changes, replace = true) {
        for (const [key, value] of Object.entries(changes))
            params.set(key, value);
        navigate({ pathname: '/manager', search: params.toString() }, { replace });
    }
    function choose(next) {
        if (next !== section)
            update({ section: next }, false);
    }
    React.useEffect(() => { document.title = title + ' · Museum Guide'; window.scrollTo(0, 0); }, [title]);
    const data = list.data;
    const props = { request, identity, refresh, revision };
    const [range, rangeEnd] = [data?.date_range?.from, data?.date_range?.to];
    return React.createElement("div", { className: "desk" },
        React.createElement("div", { className: "ds-shell" },
            React.createElement(Sections, { current: section, choose: choose }),
            React.createElement("div", { className: "ds-content ds-stack" },
                React.createElement("div", { className: "ds-heading" },
                    React.createElement("div", null,
                        React.createElement("h1", null, title),
                        ranged && list.updated && React.createElement("p", { className: "ds-stamp" },
                            !historical && React.createElement("span", { "data-live": !list.error && live === 'Live' }, list.error ? 'Offline' : live),
                            "Updated ",
                            list.updated.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }))),
                    React.createElement("div", { className: "ds-actions" },
                        ranged && React.createElement("label", { className: "ds-period" },
                            React.createElement(Glyph, { name: "calendar", size: 17 }),
                            React.createElement("select", { "aria-label": section === 'documents' ? 'Upload log date range' : 'Date range', value: period, onChange: e => update({ period: e.target.value }) },
                                React.createElement("option", { value: "today" }, "Today"),
                                React.createElement("option", { value: "7d" }, "Last 7 days"),
                                React.createElement("option", { value: "30d" }, "Last 30 days"),
                                React.createElement("option", { value: "custom" }, "Custom dates"))),
                        ranged && data && !invalid && React.createElement(Export, { key: section, section: section, query: query }),
                        React.createElement(Refresh, { onClick: reload, busy: ranged && !invalid && list.busy }),
                        section === 'documents' && React.createElement(AddDocument, null))),
                ranged && period === 'custom' && React.createElement("div", { className: "ds-actions ds-custom" },
                    React.createElement("label", null,
                        "From",
                        React.createElement("input", { type: "date", value: from, onChange: e => e.target.value && update({ from: e.target.value }) })),
                    React.createElement("label", null,
                        "To",
                        React.createElement("input", { type: "date", value: to, onChange: e => e.target.value && update({ to: e.target.value }) })),
                    React.createElement("span", { className: "ds-muted" }, "UTC dates"),
                    invalid && React.createElement("p", { className: "ds-error", role: "alert" }, "Select a valid range of up to 365 days.")),
                ranged && !invalid && React.createElement(Notice, { state: list }),
                section === 'overview' && React.createElement(React.Fragment, null,
                    data && React.createElement(Overview, { data: data, start: range, end: rangeEnd, choose: choose }),
                    React.createElement(Documents, { manager: true, overview: true, request: request, revision: revision, reload: reload }),
                    data && React.createElement(Activity, { data: data })),
                section === 'questions' && data && React.createElement(Questions, { data: data, request: request, revision: revision, reload: reload }),
                section === 'documents' && React.createElement(Documents, { manager: true, request: request, revision: revision, reload: reload }),
                section === 'documents' && data && React.createElement(React.Fragment, null,
                    React.createElement("div", { className: "ds-row ds-doc-head" },
                        React.createElement("p", { className: "ds-muted" },
                            "Earlier uploads \u00B7 ",
                            dateLabel(range, false),
                            " \u2013 ",
                            dateLabel(rangeEnd, false)),
                        React.createElement(Link, { className: "ds-inline", to: "/curator" },
                            "All uploads ",
                            React.createElement(Glyph, { name: "right", size: 16 }))),
                    !!data.new_documents?.length && React.createElement(Uploads, { manager: true, items: data.new_documents, request: request, onChanged: reload }),
                    React.createElement(Fold, { title: "Upload outcomes" },
                        React.createElement(SimpleTable, { caption: "Upload outcomes", items: data.upload_outcomes, columns: [['status', 'Result'], ['reason', 'Reason'], ['count', 'Files']] }),
                        data.public_base_url && React.createElement("p", { className: "ds-muted" },
                            "QR address \u00B7 ",
                            data.public_base_url))),
                section === 'knowledge' && React.createElement(Knowledge, { request: request, revision: revision, reload: reload }),
                section === 'ask' && React.createElement(AskDashboard, { ...props }),
                section === 'reports' && React.createElement(Reports, { ...props }),
                section === 'users' && React.createElement(Users, { ...props }))));
}
function Trend({ days, start, end }) {
    const [metric, select] = React.useState('visitors');
    const [active, point] = React.useState(null);
    const all = React.useMemo(() => {
        const known = new Map(days.map(row => [row.day.slice(0, 10), row]));
        const length = 1 + Math.round((Date.parse(end) - Date.parse(start)) / day);
        // The database omits days without scans. Use actual zeroes for those dates.
        if (!(length > 0 && length <= 366))
            return days;
        return Array.from({ length }, (_, i) => {
            const date = iso(Date.parse(start) + i * day);
            return known.get(date) || { day: date, visitors: 0, scans: 0 };
        });
    }, [days, start, end]);
    const max = Math.max(1, ...all.map(item => number(item[metric])));
    const step = Math.max(1, Math.ceil(max / (max > 40 ? 20 : 4)) * (max > 40 ? 5 : 1));
    const columns = [];
    // For long custom ranges plot weekly or monthly totals instead of tiny bars.
    const size = all.length > 120 ? 30 : all.length > 31 ? 7 : 1;
    for (let i = 0; i < all.length; i += size) {
        const group = all.slice(i, i + size);
        columns.push({ label: dateLabel(group[0].day, false), end: size > 1 ? dateLabel(group.at(-1).day, false) : '',
            total: group.reduce((sum, x) => sum + number(x[metric]), 0) });
    }
    const unit = size === 1 ? step : Math.max(1, Math.ceil(Math.max(...columns.map(c => c.total)) / 4));
    const selected = columns[active];
    return React.createElement("section", { className: "ds-panel ds-trend" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("h2", null, "Visitor activity"),
            React.createElement("div", { className: "ds-segment" }, ['visitors', 'scans'].map(k => React.createElement("button", { key: k, "aria-pressed": metric === k, onClick: () => select(k) }, k === 'scans' ? 'Scans' : 'Visitors')))),
        React.createElement("div", { className: "ds-hint", "aria-live": "polite" }, selected ?
            selected.label + (selected.end ? ' – ' + selected.end : '') + ' · ' + count(selected.total) + ' ' + (metric === 'visitors' ? 'sessions' : 'scans') :
            dateLabel(start, false) + (end !== start ? ' – ' + dateLabel(end, false) : '') + ' UTC' + (size > 1 ? ' · ' + size + '-day totals' : '')),
        React.createElement("div", { className: "ds-plot", onMouseLeave: () => point(null) },
            [4, 3, 2, 1, 0].map(n => React.createElement("div", { key: n, className: "ds-tick" },
                React.createElement("span", null, count(unit * n)))),
            React.createElement("div", { className: "ds-bars" }, columns.map((bar, i) => React.createElement("div", { key: i, className: "ds-bar-slot", tabIndex: 0, role: "img", "aria-label": bar.label + (bar.end ? ' to ' + bar.end : '') + ', ' + bar.total + ' ' + metric, onMouseEnter: () => point(i), onFocus: () => point(i), onBlur: () => point(null), onClick: () => point(i) },
                React.createElement("span", { className: "ds-bar-fill", style: { height: 100 * bar.total / (unit * 4) + '%' } }),
                i % Math.ceil(columns.length / 7) === 0 && React.createElement("small", { className: i / Math.ceil(columns.length / 7) % 2 ? 'ds-minor' : '' }, bar.label))))));
}
function Responses({ stats, choose }) {
    const total = number(stats.total), answered = number(stats.answered), refused = number(stats.refused);
    const answeredPct = total ? 100 * answered / total : 0;
    const refusedPct = total ? 100 * refused / total : 0;
    return React.createElement("section", { className: "ds-panel ds-response" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("h2", null, "Guide responses"),
            React.createElement("button", { className: "ds-icon", "aria-label": "Review questions", onClick: () => choose('questions') },
                React.createElement(Glyph, { name: "right" }))),
        React.createElement("div", { className: "ds-ring" },
            React.createElement("svg", { viewBox: "0 0 100 100", "aria-hidden": "true" },
                React.createElement("circle", { cx: "50", cy: "50", r: "43", stroke: "var(--soft)" }),
                React.createElement("circle", { cx: "50", cy: "50", r: "43", stroke: "var(--ds-amber)", pathLength: "100", strokeDasharray: answeredPct + refusedPct + ' 100' }),
                React.createElement("circle", { cx: "50", cy: "50", r: "43", stroke: "var(--ds-chart)", pathLength: "100", strokeDasharray: answeredPct + ' 100' })),
            React.createElement("div", null,
                React.createElement("strong", null, total ? Math.round(answeredPct) + '%' : '—'),
                React.createElement("small", null, "Answered"))),
        React.createElement("div", { className: "ds-key" },
            React.createElement("span", null,
                "Answered ",
                React.createElement("b", null, count(answered))),
            React.createElement("span", null,
                "Refused ",
                React.createElement("b", null, count(refused))),
            total > answered + refused && React.createElement("span", null,
                "Other ",
                React.createElement("b", null, count(total - answered - refused)))));
}
function Recent({ data }) {
    const [kind, set] = React.useState('all');
    const [expanded, expand] = React.useState(false);
    const items = [...(data.scan_feed || []).map(x => ({ ...x, kind: 'scan' })),
        ...(data.recent_questions || []).map(x => ({ ...x, kind: 'question' }))]
        .filter(item => kind === 'all' || item.kind === kind)
        .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)).slice(0, 30);
    return React.createElement("section", { className: "ds-panel ds-recent" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("h2", null, "Recent activity"),
            React.createElement("select", { "aria-label": "Activity type", value: kind, onChange: e => { set(e.target.value); expand(false); } },
                React.createElement("option", { value: "all" }, "All activity"),
                React.createElement("option", { value: "scan" }, "Scans & opens"),
                React.createElement("option", { value: "question" }, "Questions"))),
        !items.length && React.createElement("p", { className: "ds-blank ds-muted" }, "No activity recorded for this period."),
        items.slice(0, expanded ? 30 : 5).map(item => {
            const scanned = item.kind === 'scan';
            const source = ({ camera: 'Camera scan', upload: 'QR upload', paste: 'Pasted QR code', qr: 'QR scan', link: 'Direct link', collection: 'Collection' })[item.source] || 'Artwork opened';
            const body = React.createElement(React.Fragment, null,
                React.createElement("span", { className: 'ds-event-icon ' + item.kind },
                    React.createElement(Glyph, { name: scanned ? 'scan' : 'chat', size: 17 })),
                React.createElement("div", null,
                    React.createElement("b", null, scanned ? item.artifact_name || item.artifact_id : item.question),
                    React.createElement("small", null, scanned ? [source, item.artifact_id].filter(Boolean).join(' · ') :
                        [item.artifact_name || item.artifact_id, item.answer_status].filter(Boolean).join(' · '))),
                React.createElement("time", null, dateLabel(item.created_at)));
            return scanned ? React.createElement("div", { className: "ds-event", key: 's' + item.id }, body) :
                React.createElement("details", { key: 'q' + item.id },
                    React.createElement("summary", { className: "ds-event" },
                        body,
                        React.createElement(Glyph, { name: "down", size: 17 })),
                    React.createElement("p", null, item.answer || 'No answer was recorded.'));
        }),
        items.length > 5 && React.createElement("button", { className: "ds-inline", onClick: () => expand(!expanded) }, expanded ? 'Show less' : 'Show all ' + items.length));
}
function Overview({ data, start, end, choose }) {
    const days = data.visitors_per_day || [], stats = data.chatbot || {};
    const totals = [
        ['users', 'Visitor sessions', days.reduce((total, row) => total + number(row.visitors), 0)],
        ['scan', 'Scans & opens', data.scan_count],
        ['chat', 'Questions', stats.total], ['reports', 'Reports', data.problem_reports]
    ];
    return React.createElement(React.Fragment, null,
        React.createElement("div", { className: "ds-stats" }, totals.map(([icon, label, value]) => React.createElement("div", { className: "ds-panel", key: label },
            React.createElement("span", null,
                React.createElement(Glyph, { name: icon, size: 21 })),
            React.createElement("div", null,
                label,
                React.createElement("strong", null,
                    count(value),
                    icon === 'chat' && number(value) === 5000 ? '+' : ''))))),
        number(stats.total) === 5000 && React.createElement("p", { className: "ds-muted" }, "Response metrics cover the latest 5,000 questions in this period."),
        React.createElement("div", { className: "ds-charts" },
            React.createElement(Trend, { days: days, start: start, end: end }),
            React.createElement(Responses, { stats: stats, choose: choose })));
}
function Activity({ data }) {
    return React.createElement(React.Fragment, null,
        React.createElement(Recent, { data: data }),
        React.createElement(Fold, { title: "Least visited exhibits", total: data.unattended_artifacts?.length },
            React.createElement(SimpleTable, { caption: "Least visited exhibits", items: data.unattended_artifacts, columns: [['title', 'Exhibit'], ['scans', 'Scans'], ['questions', 'Questions'], ['last_scanned', 'Last scan', v => dateLabel(v)]] })));
}
function Questions({ data, request, revision, reload }) {
    const tasks = useListing(request, '/api/manager/tasks', revision);
    const [message, tell] = React.useState('');
    const [busy, working] = React.useState('');
    const [filter, select] = React.useState('pending');
    const [page, go] = React.useState(0);
    const rows = (data.failed_questions || []).filter(q => filter === 'all' || (filter === 'reviewed') === Boolean(q.reviewed_at));
    const index = Math.min(page, Math.max(0, Math.ceil(rows.length / 8) - 1));
    const stats = data.chatbot || {};
    async function change(row, task) {
        if (busy)
            return;
        working(row.id);
        tell('');
        try {
            if (task) {
                await request('/api/manager/tasks', { method: 'POST', body: { qa_id: String(row.id), artifact_id: row.artifact_id,
                        note: 'Add evidence about: ' + row.question.slice(0, 900) } });
            }
            else
                await request('/api/manager/failed/' + encodeURIComponent(row.id) + '/review', { method: 'POST' });
            tell(task ? 'Curator task created.' : 'Question marked as reviewed.');
            reload();
        }
        catch (e) {
            tell(e.message);
        }
        finally {
            working('');
        }
    }
    const metrics = [
        ['Average faithfulness', stats.avg_faithfulness], ['Estimated accuracy', stats.avg_est_accuracy],
        ['Hallucination flags', stats.hallucination_flags], ['Rating (+ / −)', [stats.thumbs_up, stats.thumbs_down].map(count).join(' / ')],
        ['Voice / text', [stats.voice, stats.text].map(count).join(' / ')],
        ['Response time (p50 / p95, ms)', [stats.latency_p50_ms, stats.latency_p95_ms].map(count).join(' / ')],
        ['Cache hits', stats.cache_hits], ['Web answers', stats.roamed],
        ...Object.entries(stats.bands || {}).map(([key, n]) => ['Confidence · ' + key, n])
    ];
    return React.createElement(React.Fragment, null,
        React.createElement("section", { className: "ds-panel ds-review" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null,
                    "Question review ",
                    React.createElement("span", { className: "ds-total" }, rows.length)),
                React.createElement("select", { "aria-label": "Review status", value: filter, onChange: e => { select(e.target.value); go(0); } },
                    React.createElement("option", { value: "pending" }, "Needs review"),
                    React.createElement("option", { value: "reviewed" }, "Reviewed"),
                    React.createElement("option", { value: "all" }, "All flagged"))),
            React.createElement("p", { className: "ds-muted" },
                "Refused answers, low support scores and negative feedback.",
                data.failed_questions?.length === 100 ? ' Showing the 100 most recent flagged questions.' : ''),
            message && React.createElement("p", { role: "status" }, message),
            !rows.length && React.createElement("p", { className: "ds-blank ds-muted" }, "No matching questions."),
            rows.slice(index * 8, index * 8 + 8).map(q => {
                const task = tasks.data?.items?.find(t => t.qa_id === q.id && t.status === 'open');
                return React.createElement("details", { key: q.id },
                    React.createElement("summary", null,
                        React.createElement("div", null,
                            React.createElement("b", null, q.question),
                            React.createElement("small", null,
                                q.artifact_name || q.artifact_id,
                                " \u00B7 ",
                                dateLabel(q.created_at))),
                        React.createElement("span", { className: "ds-tag", "data-tone": q.reviewed_at ? 'good' : 'warn' }, q.reviewed_at ? 'Reviewed' : q.answer_status),
                        React.createElement(Glyph, { name: "down", size: 16 })),
                    React.createElement("p", null, q.answer || 'No answer recorded.'),
                    React.createElement("p", { className: "ds-muted" },
                        "Faithfulness ",
                        q.faithfulness ?? '—',
                        " \u00B7 Negative ratings ",
                        count(q.thumbs_down),
                        " \u00B7 ",
                        q.artifact_id),
                    React.createElement("div", { className: "ds-actions" },
                        !q.reviewed_at && React.createElement("button", { className: "ds-button ds-primary", disabled: !!busy, onClick: () => change(q, false) }, "Mark reviewed"),
                        React.createElement("button", { className: "ds-button", disabled: !!busy || !!task, onClick: () => change(q, true) }, task ? 'Task created' : 'Create curator task')));
            }),
            React.createElement(Pager, { page: index, go: go, pages: Math.ceil(rows.length / 8) })),
        React.createElement(Fold, { title: "Curator tasks", total: tasks.data?.items?.length },
            React.createElement(Notice, { state: tasks }),
            tasks.data && React.createElement(SimpleTable, { caption: "Curator tasks", items: tasks.data.items, columns: [['artifact_id', 'Artwork'], ['note', 'Task'], ['status', 'Status'], ['created_at', 'Created', v => dateLabel(v)]] })),
        React.createElement(Fold, { title: "Common questions" },
            React.createElement(SimpleTable, { caption: "Common questions", items: data.top_questions, columns: [['question', 'Question'], ['artifact_id', 'Artwork'], ['count', 'Times asked']] })),
        React.createElement(Fold, { title: "Questions by artwork" },
            React.createElement(SimpleTable, { caption: "Questions by artwork", items: data.questions_per_artifact, columns: [['artifact_id', 'Artwork'], ['count', 'Questions']] })),
        React.createElement(Fold, { title: "Guide performance" },
            React.createElement("dl", { className: "ds-facts" }, metrics.map(([name, value]) => React.createElement("div", { key: name },
                React.createElement("dt", null, name),
                React.createElement("dd", null, value ?? '—'))))));
}
function Pager({ page, go, pages }) {
    return pages > 1 && React.createElement("div", { className: "ds-row ds-pager" },
        React.createElement("button", { className: "ds-button", disabled: !page, onClick: () => go(page - 1) }, "Previous"),
        React.createElement("span", null,
            page + 1,
            " of ",
            pages),
        React.createElement("button", { className: "ds-button", disabled: page >= pages - 1, onClick: () => go(page + 1) }, "Next"));
}
function Knowledge({ request, revision, reload }) {
    const list = useListing(request, '/api/manager/knowledge', revision, 10000);
    const [page, go] = React.useState(0);
    const [busy, start] = React.useState(false);
    const [result, set] = React.useState(null);
    const [notice, tell] = React.useState('');
    const [search, type] = React.useState('');
    const [issues, filter] = React.useState(false);
    const active = React.useRef();
    React.useEffect(() => () => active.current?.abort(), []);
    const docs = list.data?.documents || [];
    const alert = d => !!(d.error || d.files?.some(f => f.error || f.flagged) || /failed|error|attention|invalid/i.test(d.status));
    const rows = docs.filter(d => (!issues || alert(d)) && [d.folder, ...(d.artifacts || []), ...(d.files || []).map(f => f.name)]
        .join(' ').toLowerCase().includes(search.trim().toLowerCase()));
    const index = Math.min(page, Math.max(0, Math.ceil(rows.length / 10) - 1));
    async function check(rescan) {
        if (busy)
            return;
        const ctl = active.current = new AbortController();
        const timer = setTimeout(() => ctl.abort(), 20000);
        start(true);
        tell('');
        set(null);
        try {
            if (rescan) {
                await request('/api/manager/knowledge/rescan', { method: 'POST', signal: ctl.signal });
                tell('Rescan queued. Folder status updates automatically.');
                reload();
            }
            else
                set(await museumApi.check(ctl.signal));
        }
        catch (e) {
            tell(ctl.signal.aborted ? 'The check timed out. Please retry.' : e.message);
        }
        finally {
            clearTimeout(timer);
            start(false);
        }
    }
    return React.createElement(React.Fragment, null,
        React.createElement("section", { className: "ds-panel ds-system" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null, "Knowledge base"),
                React.createElement("div", { className: "ds-actions" },
                    React.createElement("button", { className: "ds-button", disabled: busy, onClick: () => check(false) }, "Check pipeline"),
                    React.createElement("button", { className: "ds-button ds-primary", disabled: busy, onClick: () => check(true) }, "Rescan now"))),
            React.createElement("div", { className: "pipeline-result", role: "status" },
                busy ? 'Working…' : notice,
                result && React.createElement(React.Fragment, null,
                    React.createElement("strong", null,
                        "Pipeline \u00B7 ",
                        result.status),
                    React.createElement("div", { className: "ds-actions" }, Object.entries(result.stages || {}).map(([name, v]) => React.createElement("span", { key: name, className: "ds-tag", "data-tone": v.status === 'PASS' ? 'good' : 'bad' },
                        name,
                        " ",
                        v.status,
                        " \u00B7 ",
                        v.ms,
                        " ms"))))),
            React.createElement(Notice, { state: list }),
            list.data && React.createElement("p", { className: "ds-muted" },
                docs.length,
                " folders \u00B7 ",
                list.data.status,
                " \u00B7 ",
                list.data.errors || 0,
                " errors")),
        React.createElement("section", { className: "ds-panel ds-folders" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("input", { type: "search", placeholder: "Search folders, files or IDs", "aria-label": "Search knowledge", value: search, onChange: e => { type(e.target.value); go(0); } }),
                React.createElement("label", null,
                    React.createElement("input", { type: "checkbox", checked: issues, onChange: e => { filter(e.target.checked); go(0); } }),
                    " Needs attention")),
            !rows.length && list.data && React.createElement("p", { className: "ds-blank ds-muted" }, "No matching folders."),
            rows.slice(index * 10, index * 10 + 10).map(d => React.createElement("details", { key: d.folder },
                React.createElement("summary", null,
                    React.createElement("div", null, d.folder),
                    React.createElement("span", { className: "ds-tag", "data-tone": alert(d) ? 'warn' : d.status?.toLowerCase() === 'ready' ? 'good' : '' }, d.status),
                    React.createElement(Glyph, { name: "down", size: 16 })),
                d.error && React.createElement("p", { className: "ds-error" }, d.error),
                React.createElement("p", { className: "ds-muted" },
                    d.artifacts?.join(', '),
                    " \u00B7 Version ",
                    d.index_version,
                    " \u00B7 ",
                    d.chunks,
                    " chunks \u00B7 ",
                    d.edges,
                    " facts \u00B7 ",
                    d.unattributed,
                    " unattributed"),
                d.files?.map(f => React.createElement("p", { key: f.name },
                    f.name,
                    " ",
                    f.error || f.flagged && ' · Instructions filtered')))),
            React.createElement(Pager, { page: index, go: go, pages: Math.ceil(rows.length / 10) })));
}
