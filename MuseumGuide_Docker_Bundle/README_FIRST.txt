Museum Guide • folder edition

1. Use Docker Desktop with Linux containers on amd64 and at least 6 GB of memory.
2. Keep images.tar and knowledge available locally. In OneDrive select Always keep on this device. The installer loads the base image, builds the folder app and downloads any missing dependencies and models.
3. For an existing installation, stop the original services and take a private BACKUP before the first start. Preserve .env.docker separately. See ../README_WORKSPACE.md for ordered upgrade commands. Do not reset the volumes.
4. For a new installation run INSTALL_AND_RUN.bat. Initial manager credentials are private in /state/manager-password.txt. Set PUBLIC_BASE_URL to the address visitors can reach before printing labels.
5. In Folders, create or open an artifact folder. Upload PDFs through Add document. A manager approves each PDF. Wait for Indexed, then download the folder QR. Print replacements for all former PDF labels.
6. Live content is in app_state under /state/storage/folders/<slug>/{documents,qr,images}. Keep the knowledge directory read-only as the original migration source. Do not drop PDFs there for ingestion.
7. Run STOP.bat before BACKUP.bat. Keep app_state, MySQL, pgvector, the knowledge source and the environment credentials together. RESTORE.bat requires an empty installation with unused volume names, the installed app image and a missing knowledge folder.
8. For browser microphone or camera access use the loopback address on the host or trusted HTTPS on another device. See ../docs/MOBILE_AND_QR.md for Android setup.
