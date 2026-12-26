# MediFlow V3.3 — Frontend refresh

This release upgrades the visual presentation of the existing React application without changing backend routes, request payloads, role checks, or clinical workflow logic.

## Visual changes
- Premium forest-green clinical navigation and soft ivory/green workspace.
- Improved typography, spacing, card depth, metric hierarchy, form focus states, table readability, modal treatment and responsive behavior.
- Subtle motion for page entry, dialogs, notifications, live status and interactive surfaces.
- Reduced-motion preference support.

## Upgrade
Copy the contents of this archive over the existing `mediflow_v3` folder, preserving `.env`, `uploads/`, and the PostgreSQL Docker volume. Then run `docker compose up --build -d`.

## Validation
The frontend dependencies could not be installed in the packaging environment, so a full `npm run build` was not available here. The user's Docker build will run the project's normal frontend build.
