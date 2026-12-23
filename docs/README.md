# Developer guide

Start with the [local setup instructions](../README.md). The dashboard talks to one FastAPI process over HTTP. The backend owns cameras, detection and storage. Closing the dashboard stops webcam capture and polling. The backend continues processing enabled IP cameras.

| Change | Start here |
| --- | --- |
| Camera validation, capture or detection rules | [Backend guide](backend/README.md) |
| Dashboard layout, requests or polling | [Frontend guide](frontend/README.md) |
| Model path or detection settings | [Model setup](../README.md#model-setup) |

Keep the API and database schema stable when changing the interface. Run both guides' checks when changing a response field. Test with temporary data and keep camera credentials, snapshots and weights out of version control.
