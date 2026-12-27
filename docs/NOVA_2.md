# NOVA 2.0.0

The previous roadmap ended at phase 12. The following phase numbers group the changes requested for 2.0.

| Phase | Changes |
| --- | --- |
| 13 | Repair WebSocket ping, downloads, invalid input handling, offline errors and the desktop launcher. |
| 14 | Share the provider, memory manager and voice controller. Route local and remote task requests through one runner with cancellation, approval, refusal and resume. |
| 15 | Rebuild navigation and chat. Share typography, colors, responsive layouts and keyboard focus across the seven views. |
| 16 | Rank matching memories by word overlap, confidence and recency. Bound the prompt context and apply the same memory retrieval to normal and streamed chats. |
| 17 | Transcribe into editable drafts, handle microphone timeouts, filter wake words, select speech voices and report actual speech playback results. |
| 18 | Limit history reads in SQLite, group memory schema creation in one transaction, defer secondary views, debounce memory searches and pause hidden polling. |
| 19 | Test the backend, tool execution, memory, browser startup and voice contracts. Smoke-test the built UI with fixture responses at two widths. |
| 20 | Update release metadata and the Windows icon. Configure E drive paths and document launch, tests and remaining environment requirements. |

## Launch

Use **scripts\NOVA_Desktop.bat** from the existing checkout. It starts FastAPI on loopback and opens the installed native build if present, otherwise Edge or the default browser. The web build lives in **frontend\dist**. Keep the API on 127.0.0.1. Local endpoints assume a trusted machine. Dashboard sign-in does not protect every local API. Do not expose the server or proxy it to an untrusted network.

## Dashboard accounts and pairing

1. Start the updated backend and web build. Open **Devices** on the NOVA computer.
2. Select **Create a local account**, enter a username and a password of 12 to 256 characters, and select **Create account**. Anyone with local access to the service can register.
3. To issue a code, sign in locally and choose **Generate Pairing Code**. The code works once and expires after five minutes. The paired session cannot create more codes.

Upgrading removes the old built-in login. Previous in-memory accounts were never saved, so create a new account after upgrading. The database in `NOVA_DATA_DIR/dashboard.db` stores salted password hashes. Accounts survive a restart. Dashboard tokens expire after one hour. Paired device registrations are in memory and must be renewed after a server restart. Logging out clears the browser token but does not revoke an already copied token.

[Desktop account form](screenshots/devices-1280.png) | [Mobile account form](screenshots/devices-390.png)

## Drafts

Chat and task drafts stay separate for each conversation while NOVA is open. Switching to another view keeps unsent text. Selecting another conversation returns to chat mode. Reloading clears drafts, and **New chat** clears the unsaved new conversation. Drafts are held in memory.

For a manually launched Ollama server, open a PowerShell session in NOVA and run the following with Ollama installed.

~~~powershell
. .\scripts\nova_environment.ps1
ollama serve
~~~

The script sets session variables. Restart an existing Ollama server under these settings before installing models. A separate Windows service needs its own OLLAMA_MODELS configuration. Model files belong under **E:\3rd Semester\Projects\NOVA\models**. Development caches and temporary files use **E:\AI-Cache**. No model is bundled. The default model is **llama3.2:3b**. Check available memory and disk space before downloading.

## Existing conversations

The 1.0 backend looked for .env and databases in the parent of the project. Version 2.0 uses NOVA\.env and NOVA\data by default. Existing databases in both locations remain separate. To reopen the old backend history, stop the backend and launch from a separate PowerShell session in the project.

~~~powershell
$env:NOVA_DATA_DIR = 'E:\3rd Semester\Projects\data'
.\scripts\NOVA_Desktop.bat
~~~

This uses the old database for both reads and subsequent writes. Close that session and restart normally to switch back. Do not overwrite an existing database to merge histories.

## Using NOVA

- **Chat** displays replies and proposed actions. Select **Run task** to submit an instruction for execution. Safe steps can run immediately. Review the exact tools and parameters in **Tasks** before approving sensitive steps. Cancellation takes effect between steps. It cannot undo completed work.
- **Memory** stores explicit facts and preferences. Settings can disable recall. Conversation history remains separate. Keep credentials out of messages and memory. Pattern matching cannot identify every secret.
- **Voice** uses Windows speech synthesis. Speech recognition can send audio to Google. The UI asks before recording. Wake-word matching filters captured speech without starting continuous background recording.
- **Devices** requires authentication for remote dispatch. Pending approvals and task status are held in memory and reset on restart.

## Database backups

The conversation, memory and task history databases use SQLite write-ahead logging with full synchronization on local disks. Close NOVA and all database clients before copying the data directory, or use the SQLite online backup API. A running database can have committed changes in its adjacent -wal file. Do not remove the -wal or -shm files manually.

## Reproduce the checks

From the existing project directory with the Python environment and frontend dependencies installed, run in a separate PowerShell session.

~~~powershell
. .\scripts\nova_environment.ps1
$env:NOVA_DATA_DIR = Join-Path $env:TEMP ('tests-' + [guid]::NewGuid())
$env:NOVA_LOGS_DIR = Join-Path $env:NOVA_DATA_DIR 'logs'
.\.venv\Scripts\python.exe -m pytest -q --tb=short
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe tests\ui_smoke.py
~~~

The browser smoke test uses installed Microsoft Edge with a local fixture server. The screenshots contain simulated telemetry. The model, live microphone, remote device and signed native installer need separate hardware or runtime checks.

[Desktop preview](screenshots/nova-1280.png) | [Phone preview](screenshots/nova-390.png)

## Verification on Windows

The full Python suite passed all 256 tests in 105 seconds with two dependency deprecation warnings. The Vite production build passed. Edge registered a test dashboard user and generated a pairing code against a loopback FastAPI server, then signed in again after restarting the server with the same isolated data directory. Edge passed the fixture-based UI checks at 1280 and 390 pixels. Windows PowerShell parsed all four project scripts. Live Ollama inference, physical audio devices, pairing with a second device and native Tauri packaging were not verified.
