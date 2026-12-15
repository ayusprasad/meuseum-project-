const recordPath = (id) => '/api/artifacts/' + encodeURIComponent(id);
let scanned;
const post = (body, signal) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
async function typed(response) {
    if (!response.ok)
        throw Error('Museum request failed (' + response.status + ')');
    return response.json();
}
export const museumApi = {
    async scan(http, body, signal) {
        const response = await http('/api/scan', post(body, signal));
        if (!response.ok)
            return { status: response.status };
        const record = await typed(response);
        if (!record.artifact_id || record.artifact_id !== record.id)
            throw Error('Mismatched record');
        if (!signal.aborted)
            scanned = { record, at: Date.now() };
        return { status: response.status, record };
    },
    async artifact(id, fromScan, signal) {
        const entry = scanned;
        if (fromScan && entry?.record.id === id && Date.now() - entry.at < 5000)
            return Response.json(entry.record);
        return fetch(recordPath(id) + (fromScan ? '?via=scan' : ''), { signal });
    },
    async source(id, page, signal) {
        const data = await typed(await fetch(recordPath(id) + '/source?page=' + page, { signal }));
        if (data.artifact_id !== id || data.page !== page)
            throw Error('Mismatched page');
        return data;
    },
    decode: (http, form, signal) => http('/api/decode-qr', { method: 'POST', body: form, signal }),
    health: (http, signal) => http('/api/health', { cache: 'no-store', signal }),
    async check(signal) {
        return (await typed(await fetch('/api/diagnostics', { cache: 'no-store', signal }))).scan_to_chat;
    },
    async chat(http, body, signal) {
        // Retry once before a response is received. Mid-stream replay would duplicate
        // tokens and analytics, so the consumer offers an explicit retry instead.
        for (let attempt = 0;; attempt++) {
            signal.throwIfAborted();
            try {
                const response = await http('/api/chat', post(body, signal));
                if (attempt || ![502, 503, 504].includes(response.status))
                    return response;
                await response.body?.cancel();
            }
            catch (error) {
                if (signal.aborted || attempt || !(error instanceof TypeError))
                    throw error;
            }
            await new Promise(resolve => setTimeout(resolve, 600));
        }
    }
};
