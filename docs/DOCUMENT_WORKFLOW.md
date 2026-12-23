# Adding and reviewing museum documents

1. Sign in to the primary guide as a curator or manager. Select **Folders** or **Documents → Artifact folders**. Create a folder with its public display name and optional description, or open the existing folder for this artifact.
2. Choose **Add document**. Select PDFs and optionally specify a globally unique alphanumeric ID for each. The app submits one file at a time and records the original name. Retrying a failed selection should include only the remaining files.
3. In **My uploads**, check for **Pending**. A manager opens the PDF from the folder or **Approval queue**, verifies that it belongs to the artifact, then approves or rejects it. A rejection reason goes to the uploader. Managers also approve their own submissions explicitly.
4. Approval moves the document through **Queued**, **Processing** and **Indexed**. Only indexed, approved documents can contribute to visitor answers. **Failed** shows a diagnostic. Fix the underlying issue and reindex the folder. For a bad original, delete it and upload a corrected PDF with a new ID.
5. Download or print the folder QR. Test it from the intended visitor network. Check the stored filename and page in a citation. The same label continues to work when documents change. **Regenerate** revokes the previous token. Replace printed labels after regeneration or an address change.
6. Managers can delete a document. Rejection and deletion immediately exclude it from retrieval and schedule any unfinished cleanup for retry. Delete remaining records, including rejected ones, before deleting a folder. A missing cover displays **No picture available**.

## Recovery

Use the [operator commands](KNOWLEDGE_FOLDERS.md) to inspect the queue and verify files, labels and vectors. A health check confirms worker availability. Indexing may still be underway. A missing or changed PDF must be restored from a matching backup or replaced through review. The worker does not accept manual changes as approval.

Leave sufficient disk space for multipart temporary files, managed copies, extraction and PostgreSQL. Upload frequency is rate limited. The application imposes no file-byte or PDF-page limit. Reading a very large source still takes time.

During a database or storage outage, restore connectivity before retrying. Restarting the app reclaims interrupted jobs, reconciles the index, repairs managed labels and isolates unrecognized PDFs. Keep one app worker per state volume. For rollback, stop the stack and restore the pre-upgrade volumes and matching environment with the previous app image on a separate empty installation. Never run two releases on the same data.

See [the dashboard build guide](../MuseumGuide_Docker_Bundle/fixes/README.md) and [Android verification](MOBILE_AND_QR.md).
