# Offline transfer restore scripts

The `backup` directory here mirrors only the shell scripts of the standalone
portable transfer. Copy them together into its `backup` directory before a
first startup. Keep the archive files, database dumps, checksums and secrets
private. Updating the scripts does not deploy any new image or change a
running container.

## Audit plan and regression checks

| Priority | Current risk | Planned safeguard | Compatibility check |
|---|---|---|---|
| High | Direct extraction can overwrite a catalogue or leave a truncated DB that looks initialized. | Verify and stage on first use. Publish the marker last and refuse ambiguous existing state. | Start twice, preserve an edit, exercise a corrupt source and interrupted publication. |
| High | A model manifest can precede its blobs during extraction. | Stage and validate before publication. | Preserve existing models and a local addition. Reject a missing blob. |
| High | A missing dump or failed table listing can leave a partial vector database. | Fail on the missing dump and restore in one transaction. | Record the actual invocation using shell stand-ins. Confirm the application role and existing grants. |
| Medium | The packaged backend omits its retrieval credential and makes an individual quarantined document block startup. | Use the installation credential and check the worker's readiness. | Run both existing share startup cases against the packaged entrypoint. |

Run the portable fixture tests from the workspace root in PowerShell. The
helper uses private temporary paths and no database or model volume.

```powershell
docker run --rm --network none --read-only --memory 128m --cpus 1 --user 0:0 --tmpfs /tmp:rw,exec,size=16m --mount "type=bind,source=$PWD\tests,destination=/tests,readonly" --mount "type=bind,source=$PWD\packaging\portable\backup,destination=/packaging/portable/backup,readonly" --workdir /tests --entrypoint python museum-guide-folders:portable-1.0 -B -m unittest -v portable_restore
docker run --rm --network none --read-only --memory 128m --cpus 1 --tmpfs /tmp:rw,size=16m --mount "type=bind,source=$PWD\tests,destination=/tests,readonly" --mount "type=bind,source=$PWD\packaging\context\glue,destination=/glue,readonly" --workdir /tests --entrypoint python museum-guide-folders:portable-1.0 -B -m unittest -v test_share_start
docker run --rm --network none --read-only --memory 128m --cpus 1 --user postgres --env MUSEUM_PG_FIXTURE=tmpfs --tmpfs /var/lib/postgresql/data:rw,size=4m --tmpfs /tmp:rw,size=96m --tmpfs /backup:rw,size=4m,mode=1777 --mount "type=bind,source=$PWD\packaging\portable\backup,destination=/input,readonly" --mount "type=bind,source=$PWD\tests,destination=/tests,readonly" --entrypoint /bin/sh pgvector/pgvector:1.0.0-pg16-trixie /tests/portable_pg_restore.sh
```
