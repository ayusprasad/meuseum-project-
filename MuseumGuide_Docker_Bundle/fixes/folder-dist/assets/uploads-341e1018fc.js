import { r as React } from './index-EerCaxE5-341e1018fc.js';
import { SimpleTable, dateLabel } from './desk-341e1018fc.js';
import { Picture } from './gallery-341e1018fc.js';
// The analytics feed includes historical submissions. Only the folder view can change a document.
export function Uploads({ items }) {
    return React.createElement(SimpleTable, { caption: "Upload history", items: items, columns: [
            ['filename', 'Document', (value, row) => React.createElement("div", { className: "du-file" },
                    React.createElement(Picture, { src: row.image_url, loading: "lazy" }),
                    value)],
            ['uploader', 'Uploaded by'], ['created_at', 'Uploaded', value => dateLabel(value)], ['status', 'Status'], ['reason', 'Details']
        ] });
}
