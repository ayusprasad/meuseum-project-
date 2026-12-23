import { r as React, L as Link, u as useNavigate } from './index-EerCaxE5-0a488b8b47.js';
import { Picture } from './gallery-0a488b8b47.js';
import { Glyph, dateLabel as time, useListing } from './desk-0a488b8b47.js';
const { useEffect, useRef, useState } = React;
const api = '/api/manager/';
const statuses = { new: 'New', in_progress: 'In progress', resolved: 'Resolved' };
const roles = { CURATOR: 'Curator', AUDIENCE: 'Audience', MANAGER: 'Manager' };
const pretty = value => String(value ?? '—').replaceAll('_', ' ');
const options = choices => Object.entries(choices).map(([key, label]) => React.createElement("option", { key: key, value: key }, label));
function useResource(path, request, revision) {
    const [version, setVersion] = useState(0);
    const { data, error, busy } = useListing(request, api + path, [revision, version].join('/'));
    return { data: error ? null : data, error, loading: busy, reload: () => setVersion(v => v + 1) };
}
function State({ resource, notice }) {
    if (resource.error)
        return React.createElement("div", { className: "ds-error ds-row", role: "alert" },
            resource.error,
            " ",
            React.createElement("button", { className: "ds-button", onClick: resource.reload }, "Retry"));
    if (resource.loading || notice)
        return React.createElement("div", { className: "ds-muted", role: "status" }, resource.loading ? 'Loading…' : notice);
    return null;
}
function Dialog({ title, close, submit, children, action, disabled }) {
    const ref = useRef(null);
    const pending = useRef(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    useEffect(() => {
        const element = ref.current;
        element.showModal();
        return () => {
            element.close();
            pending.current?.abort();
        };
    }, []);
    async function save(event) {
        event.preventDefault();
        if (pending.current || !submit || disabled)
            return;
        const controller = pending.current = new AbortController();
        const fields = Object.fromEntries(new FormData(event.currentTarget));
        setBusy(true);
        setError('');
        try {
            await submit(fields, controller.signal);
        }
        catch (err) {
            if (!controller.signal.aborted)
                setError(err.message || 'Unable to save changes.');
        }
        finally {
            pending.current = null;
            if (!controller.signal.aborted)
                setBusy(false);
        }
    }
    return React.createElement("dialog", { ref: ref, className: "dm-dialog", "aria-labelledby": "dm-title", onCancel: e => { e.preventDefault(); if (!busy)
            close(); } },
        React.createElement("form", { onSubmit: save, className: "ds-stack", "aria-busy": busy },
            React.createElement("h2", { id: "dm-title" }, title),
            React.createElement("fieldset", { disabled: busy, className: "ds-stack" }, children),
            error && React.createElement("div", { role: "alert", className: "ds-error" }, error),
            React.createElement("div", { className: "ds-actions dm-footer" },
                React.createElement("button", { type: "button", className: "ds-button", disabled: busy, onClick: close }, submit ? 'Cancel' : 'Done'),
                submit && React.createElement("button", { type: "submit", className: "ds-button ds-primary", disabled: busy || disabled }, busy ? 'Saving…' : action))));
}
function ReportEditor({ row, request, close, saved }) {
    const [reply, setReply] = useState(false);
    const [note, setNote] = useState(row.resolution_note || '');
    async function submit({ status }, signal) {
        const body = { status, resolution_note: note, assigned_to: row.assigned_to, reply };
        const result = await request(api + 'reports/' + encodeURIComponent(row.id), { method: 'PATCH', body, signal });
        if (!signal.aborted)
            saved(!reply ? 'Report saved.' : result.email_queued ? 'Report saved and reply queued.' : 'Report saved. Email could not be queued. Check the mail configuration.');
    }
    return React.createElement(Dialog, { title: "Review report", close: close, submit: submit, disabled: reply && !note.trim(), action: reply ? 'Save and reply by email' : 'Save changes' },
        React.createElement("div", { className: "dm-note" },
            React.createElement("strong", null, pretty(row.category)),
            React.createElement("div", { className: "ds-muted" }, [row.name || 'Anonymous', row.email, time(row.created_at)].filter(Boolean).join(' · ')),
            React.createElement("p", null, row.message),
            row.page_url && React.createElement("small", null, row.page_url),
            row.screenshot_path && React.createElement("a", { href: api + 'reports/' + encodeURIComponent(row.id) + '/screenshot', target: "_blank", rel: "noopener noreferrer" }, "View screenshot")),
        React.createElement("label", null,
            "Status",
            React.createElement("select", { name: "status", defaultValue: row.status }, options(statuses))),
        React.createElement("label", null,
            "Resolution note",
            React.createElement("textarea", { name: "resolution_note", rows: "4", maxLength: 4000, required: reply, value: note, onChange: event => setNote(event.target.value) })),
        row.email && React.createElement("label", { className: "dm-reply" },
            React.createElement("input", { type: "checkbox", checked: reply, onChange: e => setReply(e.target.checked) }),
            "Email this note to ",
            row.email));
}
export function Reports({ request, revision }) {
    const reports = useResource('reports', request, revision);
    const [filter, setFilter] = useState('');
    const [active, setActive] = useState(null);
    const [notice, setNotice] = useState('');
    const rows = (reports.data?.items || []).filter(row => !filter || row.status === filter);
    return React.createElement("section", { className: "ds-panel ds-stack" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("h2", null, "Visitor inbox"),
            React.createElement("select", { className: "dm-fit", "aria-label": "Filter reports by status", value: filter, onChange: e => setFilter(e.target.value) },
                React.createElement("option", { value: "" }, "All statuses"),
                options(statuses))),
        React.createElement(State, { resource: reports, notice: notice }),
        reports.data && (rows.length ? React.createElement("div", { className: "dm-inbox" }, rows.map(row => React.createElement("article", { key: row.id, className: "ds-row" },
            React.createElement("div", null,
                React.createElement("div", { className: "ds-actions" },
                    React.createElement("strong", null, pretty(row.category)),
                    React.createElement("span", { className: "ds-tag", "data-tone": row.status === 'resolved' ? 'good' : row.status === 'new' ? 'warn' : undefined }, statuses[row.status] || pretty(row.status))),
                React.createElement("p", null, row.message),
                React.createElement("small", { className: "ds-muted" },
                    row.name || 'Anonymous',
                    " \u00B7 ",
                    time(row.created_at),
                    row.screenshot_path && ' · Screenshot attached')),
            React.createElement("button", { className: "ds-button", onClick: () => { setActive(row); setNotice(''); } }, "Review")))) : React.createElement("p", { className: "ds-muted" }, filter ? 'No reports with this status.' : 'No visitor reports yet.')),
        active && React.createElement(ReportEditor, { row: active, request: request, close: () => setActive(null), saved: message => { setNotice(message); setActive(null); reports.reload(); } }));
}
function AccountEditor({ user, self, request, refresh, close, saved }) {
    const navigate = useNavigate();
    const [mode, setMode] = useState(user ? 'edit' : 'create');
    const [code, setCode] = useState(null);
    const [role, setRole] = useState(user?.role || 'CURATOR');
    const [active, setActive] = useState(Boolean(user?.is_active));
    const create = mode === 'create';
    const actions = { create: 'Create account', edit: 'Save changes', reset: 'Save new password', recover: 'Issue recovery code' };
    const target = api + 'users' + (user ? '/' + user.id : '');
    async function save(fields, signal) {
        if (mode === 'recover') {
            const result = await request(target + '/recovery-code', { method: 'POST', signal });
            if (!signal.aborted)
                setCode(result);
            return;
        }
        let body = fields;
        if (mode === 'edit') {
            body = {};
            if (role !== user.role)
                body.role = role;
            if (active !== Boolean(user.is_active))
                body.is_active = active;
            if (fields.display_name.trim() !== user.display_name)
                body.display_name = fields.display_name.trim();
            if (!Object.keys(body).length)
                return close();
        }
        if ('display_name' in body && !body.display_name.trim())
            throw new Error('Enter a display name.');
        const result = await request(target, { method: create ? 'POST' : 'PATCH', signal, body });
        if (signal.aborted)
            return;
        if (self && mode === 'reset') {
            try {
                await refresh();
            }
            finally {
                navigate('/login', { replace: true });
            }
            return;
        }
        saved(create ? 'Account created.' + (result.must_change_password ? ' A new password is required at first sign-in.' : '') :
            mode === 'reset' ? 'Password updated.' : 'Account updated.');
    }
    if (code)
        return React.createElement(Dialog, { key: "issued", title: 'Recovery code for ' + user.username, close: close },
            React.createElement("code", { className: "dm-code" }, code.code),
            React.createElement("p", null,
                "Share this code privately. It works once within ",
                code.expires_in_minutes || 15,
                " minutes and won\u2019t be shown again."));
    return React.createElement(Dialog, { key: mode, title: create ? 'Create account' : user.username, close: close, submit: save, action: actions[mode] },
        !create && React.createElement("label", null,
            "Action",
            React.createElement("select", { value: mode, onChange: e => { setRole(user.role); setActive(Boolean(user.is_active)); setMode(e.target.value); } },
                React.createElement("option", { value: "edit" }, "Edit account"),
                React.createElement("option", { value: "reset" }, "Reset password"),
                user.is_active && ['MANAGER', 'CURATOR'].includes(user.role) && React.createElement("option", { value: "recover" }, "Issue recovery code"))),
        create && React.createElement("label", null,
            "Username",
            React.createElement("input", { id: "new-username", name: "username", required: true, minLength: 3, maxLength: 80, pattern: "[A-Za-z][A-Za-z0-9_.\\-]{2,79}", title: "Start with a letter and use 3\u201380 letters, numbers, dots, underscores or hyphens", autoComplete: "off" })),
        (create || mode === 'edit') && React.createElement(React.Fragment, null,
            React.createElement("label", null,
                "Display name",
                React.createElement("input", { name: "display_name", id: "new-display", required: true, maxLength: 160, defaultValue: user?.display_name || '' })),
            create && React.createElement("label", null,
                "Email (optional)",
                React.createElement("input", { id: "new-email", type: "email", name: "email", maxLength: 255 })),
            React.createElement("div", { className: "dm-pair" },
                React.createElement("label", null,
                    "Role",
                    React.createElement("select", { id: "new-role", name: "role", disabled: self, value: role, onChange: e => setRole(e.target.value) }, options(roles))),
                !create && React.createElement("label", null,
                    "Status",
                    React.createElement("select", { disabled: self, value: active ? 'active' : 'disabled', onChange: e => setActive(e.target.value === 'active') },
                        React.createElement("option", { value: "active" }, "Active"),
                        React.createElement("option", { value: "disabled" }, "Disabled")))),
            !create && (role !== user.role || (!active && user.is_active)) && React.createElement("p", { className: "ds-muted" }, "Saving will sign this user out and invalidate existing recovery codes.")),
        (create || mode === 'reset') && React.createElement("label", null,
            create ? 'Password' : 'New password',
            React.createElement("input", { type: "password", id: create ? 'new-user-password' : 'reset-user-password', name: "password", maxLength: 1024, required: true, autoComplete: "new-password" })),
        mode === 'reset' && React.createElement("p", { className: "ds-muted" }, self ? 'You will need to sign in again.' : 'Resetting the password signs this user out.'),
        mode === 'recover' && React.createElement("p", { className: "ds-muted" }, "A new one-time code will replace any previous code for this account."));
}
function Records({ title, rows }) {
    const columns = Object.keys(rows[0]);
    return React.createElement("div", { className: "ds-scroll dm-records", tabIndex: 0, "aria-label": title },
        React.createElement("table", { className: "ds-table", "aria-label": title },
            React.createElement("thead", null,
                React.createElement("tr", null, columns.map(key => React.createElement("th", { scope: "col", key: key }, pretty(key))))),
            React.createElement("tbody", null, rows.map((row, i) => React.createElement("tr", { key: i }, columns.map(key => React.createElement("td", { key: key, "data-label": pretty(key) }, String(row[key] ?? '—'))))))));
}
export function Users({ identity, refresh, request, revision }) {
    const users = useResource('users', request, revision);
    const [editor, setEditor] = useState(null);
    const [search, setSearch] = useState('');
    const [notice, setNotice] = useState('');
    const rows = (users.data?.items || []).filter(row => [row.username, row.display_name, row.email, row.role].join(' ').toLowerCase().includes(search.trim().toLowerCase()));
    const logins = (users.data?.recent_logins || []).map(row => ({
        Time: time(row.created_at), Username: row.target, Role: roles[row.role] || row.role, Outcome: pretty(row.result)
    }));
    return React.createElement("div", { className: "ds-stack" },
        React.createElement("section", { className: "ds-panel ds-stack" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null, "Accounts"),
                React.createElement("div", { className: "ds-actions" },
                    React.createElement("input", { className: "dm-fit", value: search, onChange: e => setSearch(e.target.value), type: "search", placeholder: "Search accounts", "aria-label": "Search accounts" }),
                    React.createElement("button", { className: "ds-button ds-primary", onClick: () => setEditor({}) },
                        React.createElement(Glyph, { name: "plus", size: 17 }),
                        "Create account"))),
            React.createElement(State, { resource: users, notice: notice }),
            users.data && (rows.length ? React.createElement("div", { className: "ds-scroll dm-records", tabIndex: 0 },
                React.createElement("table", { className: "ds-table dm-accounts", "aria-label": "Accounts and status" },
                    React.createElement("thead", null,
                        React.createElement("tr", null, ['Account', 'Role', 'Status', 'Last sign-in', 'Actions'].map(label => React.createElement("th", { scope: "col", key: label }, label)))),
                    React.createElement("tbody", null, rows.map(row => React.createElement("tr", { key: row.id },
                        React.createElement("td", null,
                            React.createElement("strong", null, row.display_name),
                            React.createElement("div", { className: "ds-muted" },
                                row.username,
                                row.id === identity.id && ' · You')),
                        React.createElement("td", null, roles[row.role] || row.role),
                        React.createElement("td", null,
                            React.createElement("span", { className: "ds-tag", "data-tone": row.is_active ? 'good' : 'bad' }, row.is_active ? 'Active' : 'Disabled')),
                        React.createElement("td", { "data-label": "Last sign-in" }, row.last_login_at ? time(row.last_login_at) : 'Never'),
                        React.createElement("td", null,
                            React.createElement("button", { className: "ds-button", "aria-label": 'Manage ' + row.username, onClick: () => setEditor({ user: row }) }, "Manage"))))))) : React.createElement("p", { className: "ds-muted" }, "No matching accounts."))),
        users.data && React.createElement("details", { className: "ds-panel ds-fold" },
            React.createElement("summary", null,
                "Recent sign-ins",
                React.createElement(Glyph, { name: "down" })),
            React.createElement("div", null, logins.length ? React.createElement(Records, { title: "Recent login attempts and outcomes", rows: logins }) : React.createElement("p", { className: "ds-muted" }, "No recent sign-ins."))),
        editor && React.createElement(AccountEditor, { user: editor.user, self: !!editor.user && editor.user.id === identity.id, close: () => setEditor(null), request: request, refresh: refresh, saved: message => { setEditor(null); setNotice(message); users.reload(); } }));
}
function exportCSV(rows) {
    const keys = Object.keys(rows[0]);
    const quote = value => {
        const text = String(value ?? '');
        const guard = typeof value === 'string' && /^\s*[=+@-]/.test(text) ? "'" : '';
        return '"' + guard + text.replaceAll('"', '""') + '"';
    };
    const csv = [keys, ...rows.map(row => keys.map(key => row[key]))].map(row => row.map(quote).join(',')).join('\r\n');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' }));
    link.download = 'museum-records.csv';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function Artifact({ item }) {
    const facts = item.facts;
    const usage = item.usage;
    return React.createElement("article", { className: "dm-artifact" },
        React.createElement(Picture, { src: item.image_url, loading: "lazy" }),
        React.createElement("div", null,
            React.createElement("small", { className: "ds-muted" }, [item.artifact_no && 'Artifact ' + item.artifact_no, item.accession_no].filter(Boolean).join(' · ')),
            React.createElement("h3", null,
                React.createElement(Link, { to: '/artifact/' + encodeURIComponent(item.artifact_id) }, item.name)),
            item.value != null && React.createElement("p", null,
                String(item.value),
                " ",
                item.unit),
            facts && React.createElement("p", null, [facts.period, facts.origin, facts.material, facts.dimensions].filter(Boolean).join(' · ')),
            item.summary && React.createElement("p", null, item.summary),
            usage && React.createElement("p", null,
                usage.scans ?? '—',
                " scans \u00B7 ",
                usage.questions ?? '—',
                " questions",
                usage.avg_faithfulness != null && ' · ' + usage.avg_faithfulness + '% average faithfulness'),
            React.createElement(Link, { to: '/manager?section=documents&folder=' + encodeURIComponent(item.artifact_id) }, "Open folder"),
            item.source_pdf && React.createElement("small", { className: "ds-muted" },
                item.source_pdf,
                item.source_page && ' · Page ' + item.source_page)));
}
function Answer({ result, ask }) {
    const [notice, setNotice] = useState('');
    const rows = result.table?.length ? result.table : result.rows;
    const answer = result.headline || result.answer;
    const evidence = result.evidence;
    const query = evidence?.sql || result.query;
    const params = evidence?.params || result.parameters;
    async function copy() {
        try {
            await navigator.clipboard.writeText(answer);
            setNotice('Answer copied.');
        }
        catch {
            setNotice('Copy is unavailable in this browser.');
        }
    }
    return React.createElement("section", { className: "ds-panel ds-stack dm-answer" },
        React.createElement("div", { className: "ds-row" },
            React.createElement("span", { className: "ds-tag", "data-tone": result.status === 'answered' ? 'good' : 'warn' }, pretty(result.status || 'answered')),
            answer && React.createElement("button", { onClick: copy, className: "ds-button" }, "Copy answer")),
        notice && React.createElement("span", { role: "status" }, notice),
        result.artifact_id ? React.createElement("div", { className: "ds-actions" },
            React.createElement("small", null, result.label || 'Museum record'),
            React.createElement(Link, { className: "ds-button", to: '/artifact/' + encodeURIComponent(result.artifact_id) }, result.artifact_title || 'Open artifact')) : result.label && React.createElement("small", null, result.label),
        answer?.length > 170 ? React.createElement("p", { className: "dm-long-answer" }, answer) : React.createElement("h2", null, answer),
        (result.interpretation?.label || result.coverage?.note || result.date_range) && React.createElement("div", { className: "ds-muted" },
            result.interpretation?.label && React.createElement("div", null,
                "Interpreted as ",
                result.interpretation.label),
            result.date_range && React.createElement("div", null,
                result.date_range.from,
                " to ",
                result.date_range.to),
            result.coverage?.note),
        (result.alternatives?.length > 0 || result.suggestions?.length > 0) && React.createElement("div", { className: "ds-actions" },
            result.alternatives?.map((choice, i) => React.createElement("button", { key: i, className: "ds-button", disabled: choice.available === false || !choice.question, onClick: () => ask(choice.question) }, choice.label)),
            result.suggestions?.map(text => React.createElement("button", { key: text, className: "ds-button", onClick: () => ask(text) }, text))),
        rows?.length > 0 && React.createElement("div", { className: "ds-stack" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h3", null, "Matching records"),
                React.createElement("button", { className: "ds-button", onClick: () => exportCSV(rows) },
                    React.createElement(Glyph, { name: "download", size: 17 }),
                    "Export CSV")),
            React.createElement(Records, { title: "Matching records", rows: rows })),
        result.artifacts?.slice(0, 10).map(item => React.createElement(Artifact, { key: item.artifact_id, item: item })),
        (evidence || query) && React.createElement("details", null,
            React.createElement("summary", null, "Query details and sources"),
            query && React.createElement("pre", null,
                React.createElement("code", null, query)),
            params?.length > 0 && React.createElement("p", null,
                "Parameters \u00B7 ",
                params.map(String).join(', ')),
            evidence?.row_count != null && React.createElement("p", null,
                evidence.row_count,
                " rows"),
            evidence?.data_as_of && React.createElement("p", null,
                "Data as of ",
                evidence.data_as_of),
            evidence?.sources?.length > 0 && React.createElement("p", null,
                "Sources \u00B7 ",
                evidence.sources.map(source => source.name).join(', '))));
}
const examples = ['How many scans today?', 'What is the least visited artifact?', 'What is the most common material?', 'Which artifact has the longest recorded physical dimension?'];
export function AskDashboard({ request, revision }) {
    const connection = useResource('ask/status', request, revision);
    const [question, setQuestion] = useState('');
    const [busy, setBusy] = useState(false);
    const [result, setResult] = useState(null);
    const [error, setError] = useState('');
    const pending = useRef(null);
    useEffect(() => () => pending.current?.abort(), []);
    async function ask(value) {
        const text = value.trim();
        if (!text || pending.current)
            return;
        const controller = pending.current = new AbortController();
        setQuestion(text);
        setBusy(true);
        setResult(null);
        setError('');
        try {
            const reply = await request(api + 'ask', { method: 'POST', body: { question: text }, signal: controller.signal });
            if (!controller.signal.aborted)
                setResult(reply);
        }
        catch (err) {
            if (!controller.signal.aborted)
                setError(err.message || 'Unable to answer this question. Try again.');
        }
        finally {
            pending.current = null;
            if (!controller.signal.aborted)
                setBusy(false);
        }
    }
    return React.createElement("div", { className: "ds-stack" },
        React.createElement("section", { className: "ds-panel ds-stack" },
            React.createElement("div", { className: "ds-row" },
                React.createElement("h2", null, "Explore museum data"),
                connection.data && React.createElement("span", { className: "ds-tag", "data-tone": connection.data.ready ? 'good' : 'warn' }, connection.data.ready ? 'Read-only analytics connected' : 'Analytics unavailable')),
            React.createElement(State, { resource: connection }),
            connection.data && !connection.data.ready && React.createElement("p", { className: "ds-muted" },
                connection.data.message,
                " You can still ask about the collection."),
            React.createElement("form", { className: "dm-question", onSubmit: e => { e.preventDefault(); ask(question); }, "aria-busy": busy },
                React.createElement("input", { id: "dashboard-question", "aria-label": "Your question", placeholder: "Ask about exhibits, visits or questions\u2026", value: question, onChange: e => setQuestion(e.target.value), maxLength: 500, required: true, disabled: busy }),
                React.createElement("button", { className: "ds-button ds-primary", disabled: busy || !question.trim() }, busy ? 'Asking…' : 'Ask')),
            React.createElement("div", { className: "ds-actions dm-examples", "aria-label": "Example questions" }, examples.map(text => React.createElement("button", { key: text, className: "ds-button", onClick: () => ask(text), disabled: busy }, text))),
            busy && React.createElement("p", { role: "status" }, "Checking museum records\u2026"),
            error && React.createElement("p", { className: "ds-error", role: "alert" }, error)),
        result && React.createElement("div", { "aria-live": "polite" },
            React.createElement(Answer, { result: result, ask: ask })));
}
