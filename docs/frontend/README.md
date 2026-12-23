# Frontend

[Setup](../../README.md) · [Developer guide](../README.md)

## Where to make changes

- `src/components/AuthForm.tsx` shares validation and password visibility controls across sign-in and signup.
- `src/useWebcam.ts` opens a video-only browser stream, uploads one JPEG at a time and releases the camera on stop or unmount.
- `src/App.tsx` owns session restoration, logout, camera selection, model status and the dashboard layout.
- `src/components/CameraForm.tsx` handles add, edit and connection tests. A blank RTSP field on edit keeps the stored URL.
- `src/components/CameraList.tsx` displays status and handles start, stop and delete.
- `src/components/AlertGrid.tsx` displays snapshots, local timestamps, pagination and delete confirmation.
- `src/api.ts` owns the API address, response types and fetch error handling.
- `src/usePoll.ts` owns scheduling and cancellation. The next timer starts after a request finishes. Changing the path or refreshing cancels the previous request.
- `src/index.css` contains Tailwind imports and shared styles.

## Check changes

From `frontend/`, run `npm run build` for TypeScript and production bundling. For a manual check, start both services and open http://localhost:5173. Verify the model status, open Add Camera and cancel. With the backend stopped, check that the dashboard reports a connection error and recovers when the backend returns.

Camera and health checks run every five seconds. Alerts refresh every two seconds and start with twelve results. Keep snapshot URLs stable so the browser can reuse cached images.
